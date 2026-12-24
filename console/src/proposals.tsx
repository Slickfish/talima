// What the instance proposes during a turn (UI-1): a statement to keep, a claim to judge, a search to allow. Nothing
// is written or sent until a person confirms it here (Law 3), and each confirmation goes to a route this page names,
// never to one a proposal names. What is kept or sent of a question goes at the level its record is at, which can be
// higher than the one it was asked at: so neither is offered before that record is there to read.
import type { ComponentChildren } from "preact";
import { useState } from "preact/hooks";
import { type Body, act } from "./api";
import { UNDECLARED, many } from "./format";
import { Given, Shown } from "./text";

/** What the question that brought a proposal was asked with. */
export type AskedWith = { message: string; classification: string; work_unit: string; accountable: string; scope: string };
export type Proposal = Body & { type?: string };
/** `level` is the one the turn's record is at; null while there is no record to read it from. */
type Offer = { proposal: Proposal; asked: AskedWith; level: string | null; gone: () => void; again: () => void };

type Work = { state: "offered" | "sending" | "done" | "failed"; say: ComponentChildren };

/** A proposal, what can be done with it, and what became of that. */
function Card({ title, children, acts, work, gone }: {
  title: string; children: ComponentChildren; acts?: ComponentChildren; work?: Work; gone: () => void;
}) {
  return (
    <section class="proposal" aria-label={title}>
      <h3>{title}</h3>
      {children}
      <p aria-live="polite" class={work?.state === "failed" ? "failure" : "said"}>{work?.state === "sending" ? "Sending…" : work?.say}</p>
      <div class="acts">{acts}<button type="button" class="quiet" onClick={gone}>Dismiss</button></div>
    </section>
  );
}

function useAct(): Work & { send: (path: string, body: Body, done: (data: Body) => ComponentChildren) => Promise<boolean> } {
  const [now, setNow] = useState<Work>({ state: "offered", say: "" });
  return {
    ...now,
    async send(path, body, done) {
      setNow({ state: "sending", say: "" });
      const got = await act<Body>(path, body);
      setNow(got.ok ? { state: "done", say: done(got.data) } : { state: "failed", say: <Shown text={got.say} /> });
      return got.ok;
    },
  };
}

function Statement({ proposal, asked, level, gone }: Offer & { level: string }) {
  const work = useAct();
  const claims = Array.isArray(proposal.triples) ? (proposal.triples as Body[]) : [];
  const sentence = String(proposal.sentence ?? "");
  const shaped = Boolean(proposal.shaped);
  const marked = level === UNDECLARED ? "" : level;
  return (
    <Card title={shaped ? "Keep this as something you stated?" : "Stated, and it cannot be kept"} gone={gone} work={work}
      acts={shaped && work.state !== "done" && (
        <button type="button" class="primary" disabled={work.state === "sending"} onClick={() => void work.send("/kb/assert/confirm", {
          sentence, confirmed: true, classification: marked, work_unit: asked.work_unit,
        }, (data) => (Number(data.stored) > 0 ? `Kept, as ${many(Number(data.stored), "claim")}.` : <>Nothing was kept. <Shown text={String(data.detection_reason ?? "")} /></>))}>
          Keep it
        </button>
      )}>
      <blockquote class="words"><Shown text={sentence} /></blockquote>
      {shaped
        ? <ul class="claims">{claims.map((c) => <li><Shown text={`${c.subject} ${c.relation} ${c.object}`} /></li>)}</ul>
        : <p class="meta">No subject, verb and object could be made of it. State it again as one plain sentence.</p>}
      {shaped && marked && <p class="meta">As this answer's record is, it would be marked <Shown text={marked} /></p>}
    </Card>
  );
}

export function Judge({ proposal, gone }: Pick<Offer, "proposal" | "gone">) {
  const work = useAct();
  const answers = (proposal.answers ?? {}) as Record<string, Body>;
  const rests = Number(proposal.rests_on) || 0;
  return (
    <Card title="Is this claim right?" gone={gone} work={work}
      acts={work.state !== "done" && ([["right", "Right"], ["wrong", "Wrong"], ["not_sure", "Not sure"]] as const).filter(([key]) => answers[key]).map(([key, words]) => (
        <button type="button" class={`verdict ${key}`} disabled={work.state === "sending"}
          onClick={() => void work.send("/outcome/confirm", answers[key], () => `Recorded: ${words.toLowerCase()}.`)}>{words}</button>
      ))}>
      <blockquote class="words"><Shown text={`${proposal.subject} ${proposal.relation} ${proposal.object}`} /></blockquote>
      <p class="meta">{rests === 0 ? "No turn has been given it as a source yet." : `It was given as a source in ${many(rests, "turn")}.`}</p>
    </Card>
  );
}

function Search({ asked, level, gone, again }: Offer & { level: string }) {
  const work = useAct();
  if (level !== UNDECLARED && level !== "UNOFFICIAL") {
    return (
      <Card title="A web search could help" gone={gone}>
        <p class="meta">It would send the question outside this instance, so this page does not offer it for a record at <Shown text={level} /></p>
      </Card>
    );
  }
  return (
    <Card title="Search the web for this?" gone={gone} work={work}
      acts={work.state !== "done" && (
        <button type="button" class="primary" disabled={work.state === "sending"} onClick={async () => {
          if (await work.send("/search/confirm", { query: asked.message, confirmed: true }, () => "Allowed, once.")) again();
        }}>
          Search and ask again
        </button>
      )}>
      <p class="meta">
        The question leaves this instance for the search engine, once, exactly as you wrote it. It is then asked again,
        with what the search finds.
      </p>
    </Card>
  );
}

function Notice({ proposal, gone }: Offer) {
  const { type } = proposal;
  if (type === "web_search") {
    return <Card title="The web search gave this answer nothing" gone={gone}><p class="meta"><Shown text={String(proposal.detail ?? "")} /></p></Card>;
  }
  if (type === "semantic_duplicates") {
    return <Card title="Some claims look like duplicates" gone={gone}><p class="meta">{many(Number(proposal.count) || 0, "pair")} wait for a review.</p></Card>;
  }
  if (type === "cortex_drift") {
    return (
      <Card title="The association graph has changed more than usual" gone={gone}>
        <p class="meta">The distance is {Number(proposal.distance).toFixed(2)}, and it is judged <Given text={String(proposal.severity)} /></p>
      </Card>
    );
  }
  return (
    <Card title="The instance reports something" gone={gone}>
      <p class="meta"><Given text={String(type ?? "an alert")} /> <Shown text={String(proposal.detail ?? proposal.action ?? "")} /></p>
    </Card>
  );
}

export function ProposalCard(offer: Offer) {
  const { proposal: { type, action }, level } = offer;
  const search = type === "web_search" && action !== "not_recorded";
  if (type === "assertion" || search) {
    if (level === null) return null;
    return search ? <Search {...offer} level={level} /> : <Statement {...offer} level={level} />;
  }
  return type === "label_question" ? <Judge {...offer} /> : <Notice {...offer} />;
}
