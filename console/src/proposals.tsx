// What the instance proposes during a turn (UI-1): a statement to keep, a claim to judge, a search to allow. Nothing
// is written or sent until a person confirms it here (Law 3), and each confirmation goes to a route this page names,
// never to one a proposal names. What is kept or sent of a question goes at the level its record is at, which can be
// higher than the one it was asked at: so neither is offered before that record is there to read.
import type { ComponentChildren } from "preact";
import { useState } from "preact/hooks";
import { type Body, act } from "./api";
import { EMPTY, type Fact, FactForm, Refused, Row, whole } from "./fact";
import { UNDECLARED, many } from "./format";
import { NOTHING_CAME, SETUP, WordsToSend, mayLeave } from "./search";
import { Given, Shown } from "./text";

/** What the question that brought a proposal was asked with. */
export type AskedWith = { message: string; classification: string; work_unit: string; accountable: string; scope: string };
export type Proposal = Body & { type?: string };
/** `level` is the one the turn's record is at; null while there is no record to read it from. */
type Offer = {
  proposal: Proposal; asked: AskedWith; level: string | null; busy: boolean; gone: () => void;
  again: (search: string) => boolean;                                            // asks it again; whether a turn was begun
};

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

const partsOf = ({ subject, relation, object }: Fact): Fact => ({ subject, relation, object });

/** A sentence that was noticed (CM-3): the row the instance makes of it, to keep or to change; or the three boxes, with what was
 *  read of it filled in, which is a guess until the person has looked. */
function Statement({ proposal, asked, level, gone }: Offer & { level: string }) {
  const work = useAct();
  const claims = Array.isArray(proposal.triples) ? (proposal.triples as Array<Fact & { as_parsed?: Fact }>) : [];
  const first = claims[0] && partsOf(claims[0].as_parsed ?? claims[0]);                 // as it was written, for the boxes
  const sentence = String(proposal.sentence ?? "");
  const shorter = proposal.shorter as Fact | undefined;
  const [changing, setChanging] = useState<Fact | null>(first ? null : { ...EMPTY, ...(proposal.form as Fact | undefined) });
  const marked = level === UNDECLARED ? "" : level;
  const more = { classification: marked, work_unit: asked.work_unit };
  const words = <blockquote class="words"><Shown text={sentence} /></blockquote>;
  const mark = marked && <p class="meta">As this answer's record is, it would be marked <Shown text={marked} /></p>;
  if (changing) {
    return (
      <Card title="Keep this as something you stated?" gone={gone}>
        {words}
        <FactForm start={changing} more={more} first={!!first} shorter={first ? undefined : shorter}>
          {!first && (
            <p class="meta">
              {whole(changing) ? "This is how it was read, and that may be wrong. Change what is, and see what would be kept."
                : "No whole statement could be read of it. Say it in three parts, and see what would be kept."}
            </p>
          )}
          {mark}
        </FactForm>
      </Card>
    );
  }
  const keep = (body: Body) => void work.send("/kb/assert/confirm", { ...body, ...more, confirmed: true },
    (data) => (Number(data.stored) > 0 ? `Kept, as ${many(Number(data.stored), "claim")}.` : <>Nothing was kept. <Refused said={data} /></>));
  const sending = work.state === "sending";
  return (
    <Card title="Keep this as something you stated?" gone={gone} work={work}
      acts={work.state !== "done" && (
        <>
          <button type="button" class="primary" disabled={sending} onClick={() => keep({ sentence })}>Keep it</button>
          <button type="button" class="quiet" disabled={sending} onClick={() => setChanging(first ?? EMPTY)}>Change it</button>
        </>
      )}>
      {words}
      <ul class="words claims">{claims.map((claim) => <li><Row of={claim} /></li>)}</ul>
      {shorter && work.state !== "done" && (
        <p class="meta">
          It says two things, and one long fact is seldom found again. To put the first alone in the boxes:{" "}
          <button type="button" class="link" disabled={sending} onClick={() => setChanging({ ...first, object: shorter.object } as Fact)}>
            <Row of={shorter} />
          </button>
        </p>
      )}
      {mark}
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

function Search({ asked, level, busy, gone, again }: Offer & { level: string }) {
  if (!mayLeave(level)) {
    return (
      <Card title="A web search could help" gone={gone}>
        <p class="meta">It would send the question outside this instance, so this page does not offer it for a record at <Shown text={level} /></p>
      </Card>
    );
  }
  return (
    <Card title="Search the web for this?" gone={gone}>
      <p class="meta">The question is then asked again, with what the search finds.</p>
      <WordsToSend start={asked.message} act="Search and ask again" busy={busy} send={(words) => {
        const went = again(words);
        if (went) gone();
        return went;
      }} />
    </Card>
  );
}

function Notice({ proposal, gone }: Offer) {
  const { type } = proposal;
  if (type === "web_search") {
    const why = String(proposal.why ?? "");
    const silent = Array.isArray(proposal.silent) ? proposal.silent.map(String) : [];
    return (
      <Card title={proposal.action === "not_confirmed" ? "No web search was made" : "The web search gave this answer nothing"} gone={gone}>
        <p class="meta">
          <Shown text={NOTHING_CAME[why] ?? String(proposal.detail ?? "")} />{silent.length > 0 && <> <Shown text={silent.join("; ")} /></>}
          {["unreachable", "refused_json", "not_understood"].includes(why) && <> <a href={SETUP}>How to set one up</a></>}
        </p>
      </Card>
    );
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
  const search = type === "web_search" && action === "proposed";
  if (type === "assertion" || search) {
    if (level === null) return null;
    return search ? <Search {...offer} level={level} /> : <Statement {...offer} level={level} />;
  }
  return type === "label_question" ? <Judge {...offer} /> : <Notice {...offer} />;
}
