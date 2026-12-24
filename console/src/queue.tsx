// What stands above the answers that wait for a review (UF-1): the questions about single claims (CL-2) that nobody has
// answered. Ask shows each once, as a card on the next answer; here it stays until somebody answers it.
import { useEffect, useState } from "preact/hooks";
import { type Got, levelsOf, read } from "./api";
import { Judge, type Proposal } from "./proposals";
import { Shown } from "./text";

type Open = { questions: Proposal[]; in_force: string };

export function Questions({ level, seen }: { level: string; seen: number }) {
  const [got, setGot] = useState<Got<Open> | null>(null);
  const [gone, setGone] = useState<number[]>([]);
  useEffect(() => { void read<Open>("/outcome/questions", { classification: level }).then(setGot); }, [level, seen]);
  if (!got) return null;
  if (!got.ok) return levelsOf(got).length ? null : <p class="failure">The questions about single claims could not be read. <Shown text={got.say} /></p>;
  const left = got.data.questions.filter((question) => !gone.includes(Number(question.belief_id)));
  if (left.length === 0) {
    return got.data.in_force === "on" ? null : <p class="meta">This instance asks no questions about single claims: <code>NEXUS_LABEL_QUESTIONS</code> is off.</p>;
  }
  return (
    <div class="questions" role="group" aria-label="Questions about single claims">
      {left.map((question) => (
        <Judge key={String(question.belief_id)} proposal={question} gone={() => setGone([...gone, Number(question.belief_id)])} />
      ))}
    </div>
  );
}
