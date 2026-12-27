// Beside a record (UI-1), under what a person says of it: the evidence someone else can check.
import { useEffect, useState } from "preact/hooks";
import { type Failed, read, save } from "./api";
import { UNDECLARED, many, short } from "./format";
import type { Kept } from "./record";
import { Given, Shown } from "./text";

type Evidence = {
  commitments: Record<string, string>; proof: { block?: { index: number } };
  signatures: Array<{ signed: string; block_index: number; key_id: string }>; anchors: Array<Record<string, unknown>>;
};
/** The fields a person is likely to disclose, in words, in the order they are offered. The rest keep their own name. */
const FIELDS: Record<string, string> = {
  ts: "When it was", model_id: "The model", accountable_identity: "Who is accountable for it",
  work_unit_id: "The work unit", scope: "The scope", injected: "Its sources, and what it says of their use",
  request_hash: "The request's hash", query_hash: "The question's hash", response_hash: "The reply's hash",
  answer_hash: "The answer's hash", reference_gateway: "What the reference gateway withheld", lineage_id: "The record's id",
};
const MARKING = "classification";
const AT_FIRST = ["ts", "model_id"];

export function EvidenceBox({ kept }: { kept: Kept }) {
  const [held, setHeld] = useState<Evidence | null>(null);
  const [failure, setFailure] = useState<Failed | null>(null);
  const canSay = (name: string) => !kept.disposed || kept.disposed.keeps.includes(name);           // the rest of a disposed record is gone
  const [chosen, setChosen] = useState<string[]>(AT_FIRST.filter(canSay));
  const [said, setSaid] = useState("");
  const path = `/lineage/${encodeURIComponent(kept.lineage_id)}/credential`;
  useEffect(() => {
    if (kept.sealed_block === null) return;
    void read<Evidence>(path).then((got) => (got.ok ? setHeld(got.data) : setFailure(got)));
  }, [kept.lineage_id, kept.sealed_block]);

  async function make() {
    setSaid("");
    const got = await read<Record<string, unknown>>(path, { disclose: chosen.join(",") });
    if (!got.ok) { setFailure(got); return; }
    setFailure(null);
    save(`nexus-evidence-${short(kept.lineage_id)}.json`, `${JSON.stringify(got.data, null, 1)}\n`);
    setSaid("The evidence file was made.");
  }
  async function key() {
    const got = await read<Record<string, unknown>>("/identity");
    if (!got.ok) { setFailure(got); return; }
    save("nexus-identity.json", `${JSON.stringify(got.data, null, 1)}\n`);
    setSaid("The key file was made.");
  }
  if (kept.sealed_block === null) {
    return (
      <section class="box" aria-labelledby="evidence">
        <h2 id="evidence">Evidence</h2>
        <p class="meta">The record is not sealed yet. Evidence can be made of it once it is.</p>
      </section>
    );
  }
  const fields = held ? [...Object.keys(FIELDS).filter((f) => f in held.commitments),
    ...Object.keys(held.commitments).filter((f) => !(f in FIELDS) && f !== MARKING)].filter(canSay) : [];
  const offer = (names: string[]) => names.map((name) => (
    <label class="tick">
      <input type="checkbox" name="disclose" value={name} checked={chosen.includes(name)}
        onChange={() => setChosen(chosen.includes(name) ? chosen.filter((c) => c !== name) : [...chosen, name])} />
      <span>{FIELDS[name] ?? <Given text={name} />}</span>
    </label>
  ));
  const known = fields.filter((name) => name in FIELDS);
  const others = fields.filter((name) => !(name in FIELDS));
  const signature = held?.signatures[0];
  return (
    <section class="box" aria-labelledby="evidence">
      <h2 id="evidence">Evidence</h2>
      {held && (
        <>
          <p class="meta">Choose what the file discloses. Every other field stays sealed in it, and whoever receives it can still check the record.</p>
          <fieldset>
            <legend>Disclose</legend>
            {offer(known)}
            {others.length > 0 && <details><summary>{many(others.length, "more field")}</summary>{offer(others)}</details>}
          </fieldset>
          {MARKING in held.commitments && <p class="meta">Its classification is always disclosed.</p>}
          {kept.marking_in_force !== (kept.classification ?? UNDECLARED) && (
            <p class="warn">
              This record is at <Shown text={kept.marking_in_force} /> now, and the file cannot say so. It carries{" "}
              {kept.classification ? <>the classification that was sealed: <Shown text={kept.classification} /></> : "what was sealed, with no classification in it."}
            </p>
          )}
          <button type="button" class="primary" onClick={() => void make()}>Make the evidence file</button>
          <button type="button" class="quiet" onClick={() => void key()}>Make the instance's key file</button>
          <p class="meta">
            Whoever checks it runs <code>talima-verify</code> on the two files, without this instance. Send the key file by
            another way than the evidence: a key that comes with it proves less.
          </p>
          <h3>Proof</h3>
          <p class="meta">
            {signature ? <>Block {signature.block_index} was signed {signature.signed === "seal" ? "as it was sealed" : "after it was sealed, when this evidence was asked for"}. The key: <code><Shown text={short(signature.key_id)} /></code></> : "No signature."}
          </p>
          <p class="meta">
            {held.anchors.length ? "It carries an outside authority's stamp of when, which talima-verify checks with that authority's certificate." : "No outside authority has stamped when: its time is this instance's own word."}
          </p>
        </>
      )}
      <div aria-live="polite">
        {said && <p class="said good">{said}</p>}
        {failure && <p class="failure" role="alert">No evidence was made. <Shown text={failure.say} /></p>}
      </div>
    </section>
  );
}
