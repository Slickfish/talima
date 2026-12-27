// The Trace page (UI-1): the records, one of them opened, and what a person does with it. What is asked for is kept
// in the page's address, so a record or a search can be handed to someone who may open it.
//
// ONE LEVEL ON THE SCREEN. The list shows records at one level, and an opened record is never drawn beside a list at
// another: opening it moves the list to its level, and choosing another level closes it, or stops its being opened.
import { useEffect, useRef, useState } from "preact/hooks";
import type { Failed } from "./api";
import { type Opened, RecordView, openRecord } from "./record";
import { AWAITING, type Asked, NOTHING_ASKED, Records } from "./records";
import { type Reading, ReviewBox } from "./review";
import { EvidenceBox } from "./side";
import { Shown } from "./text";

type Address = { id: string; asked: Asked };

function fromAddress(): Address {
  const given = new URLSearchParams(window.location.search);
  const asked = { ...NOTHING_ASKED };
  for (const name of Object.keys(asked) as Array<keyof Asked>) asked[name] = given.get(name) ?? "";
  return { id: given.get("id") ?? "", asked };
}

function toAddress({ id, asked }: Address): string {
  const given = Object.entries({ id, ...asked }).filter(([, value]) => value !== "");
  const query = new URLSearchParams(given).toString();
  return query ? `/trace?${query}` : "/trace";
}

export function Trace() {
  const [at, setAt] = useState<Address>(fromAddress);
  const [read, setRead] = useState<Opened | null>(null);
  const [failure, setFailure] = useState<Failed | null>(null);
  const [seen, setSeen] = useState(0);
  const [reading, setReading] = useState<Reading>("");      // of the open record, after an act on it
  const wanted = useRef("");                                // the record asked for last: an earlier one is not opened
  const readings = useRef({ begun: 0, shown: 0 });          // the last begun is spoken of; an earlier one that ends later is not shown
  const opened = read?.kept.lineage_id === at.id ? read : null;
  const level = opened?.kept.marking_in_force ?? "";

  function go(next: Address, how: "push" | "replace") {
    wanted.current = next.id;
    if (how === "push") history.pushState(null, "", toAddress(next));
    else history.replaceState(null, "", toAddress(next));
    setAt(next);
  }
  useEffect(() => {
    const back = () => { const there = fromAddress(); wanted.current = there.id; setAt(there); };
    window.addEventListener("popstate", back);
    return () => window.removeEventListener("popstate", back);
  }, []);
  /** Reads a record and shows it. `again`: it is shown already, and stays, and is said to be old, where it cannot be read. */
  async function open(id: string, again = false): Promise<void> {
    wanted.current = id;
    const nth = ++readings.current.begun;
    setReading(again ? "reading" : "");
    const got = await openRecord(id);
    if (wanted.current !== id) return;                      // another record was asked for while this one was read
    if (again && nth === readings.current.begun) setReading("ok" in got ? "failed" : "read");
    if ("ok" in got) {
      if (!again) { setFailure(got); setRead(null); }
      return;
    }
    if (nth < readings.current.shown) return;
    readings.current.shown = nth;
    const asked = fromAddress().asked;
    if (asked.classification && asked.classification !== got.kept.marking_in_force) {
      go({ id, asked: { ...asked, classification: got.kept.marking_in_force } }, "replace");
    }
    setFailure(null);
    setRead(got);
  }
  /** A record once more, after something was said of it: unless the person has gone on to another, which stays where it is. */
  async function again(id: string): Promise<void> {
    setSeen((n) => n + 1);
    if (wanted.current === id) await open(id, true);
  }
  useEffect(() => {
    if (at.id) void open(at.id);
    else { wanted.current = ""; setRead(null); setFailure(null); }
  }, [at.id]);

  function ask(asked: Asked) {
    const elsewhere = asked.classification !== at.asked.classification && asked.classification !== level;
    go({ id: elsewhere ? "" : at.id, asked }, "replace");
  }
  function shown(first: string, listed: string) {
    const now = fromAddress();
    if (!now.id && [listed, ""].includes(now.asked.classification)) go({ ...now, id: first }, "replace");
  }
  return (
    <main id="page" class="trace">
      <Records asked={at.asked} ask={ask} open={at.id} beside={level} seen={seen}
        pick={(id) => go({ ...at, id }, "push")} shown={shown} />
      {opened
        ? <RecordView key={opened.kept.lineage_id} opened={opened} />
        : (
          <article class="record" aria-label="Record">
            {failure
              ? <><h1>{failure.status === 404 ? "No such record" : "This record could not be read"}</h1>
                <p class="failure" role="alert">{failure.status === 404 ? "This instance holds no record with that id." : <Shown text={failure.say} />}</p></>
              : <><h1>Trace</h1>
                <p class="empty">{at.id ? "Reading the record…" : "Choose a record to see what the model was shown and what it did."}</p></>}
          </article>
        )}
      <aside class="side" aria-label="Review and evidence">
        {opened && (
          <>
            <ReviewBox key={`review-${opened.kept.lineage_id}`} kept={opened.kept} words={opened.words}
              reviewed={() => again(opened.kept.lineage_id)} reading={reading}
              next={at.asked.review === AWAITING ? () => { go({ ...at, id: "" }, "push"); setSeen(seen + 1); } : undefined} />
            <EvidenceBox key={`evidence-${opened.kept.lineage_id}`} kept={opened.kept} />
          </>
        )}
      </aside>
    </main>
  );
}
