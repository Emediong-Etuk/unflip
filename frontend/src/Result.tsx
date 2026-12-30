import { useCallback, useEffect, useRef, useState } from "react";
import { api, type EventT, type RowT, type RunT } from "./api";
import { Badge, Diff, plural, Problem, STATES, Title, useAction } from "./bits";
import { Feed, Tiles } from "./Checking";
import { tour } from "./tour";

const FILTERS: [string, string][] = [["you", "Needs you"], ["changed", "Changed"], ["lost", "Lost"], ["unclear", "Unclear to code"], ["repaired", "Repaired"], ["kept", "Kept"], ["decided", "You decided"]];
const PAGE = 10;

export default function Result({ run, events, reload, go }: { run: RunT; events: EventT[]; reload: () => Promise<void>; go: (id: string | null) => void }) {
  const { counts } = run, need = counts.final.NEEDS_YOU ?? 0;
  const [show, setShow] = useState(need ? "you" : "changed"), [rows, setRows] = useState<RowT[]>([]), [total, setTotal] = useState(0), [tiles, setTiles] = useState("");
  const [offer, setOffer] = useState(() => run.kind === "demo" && !localStorage.getItem("unflip:toured"));
  const act = useAction(), more = useAction(), turn = useRef(0), [trouble, setTrouble] = useState<string | null>(null);

  const load = useCallback(async (filter: string, offset: number) => {
    const mine = ++turn.current;
    const r = await api<{ total: number; rows: RowT[] }>(`/runs/${run.id}/rows?show=${filter}&offset=${offset}&limit=${PAGE}`);
    if (mine !== turn.current) return;
    setTotal(r.total);
    setRows((old) => (offset ? [...old, ...r.rows] : r.rows));
  }, [run.id]);
  useEffect(() => {  // not through useAction: it ignores a second click while the first is loading, and here the last click must win
    let current = true;
    setTrouble(null);
    load(show, 0).catch((e: Error) => { if (current) setTrouble(e.message); });
    return () => { current = false; };
  }, [show, load]);
  useEffect(() => { api<{ tiles: string }>(`/runs/${run.id}/tiles`).then((t) => setTiles(t.tiles)).catch(() => {}); }, [run.id, counts]);

  const decide = useCallback((n: number, choice: "original" | "new" | "undo") => act.run(async () => {
    const r = await api<{ row: RowT }>(`/runs/${run.id}/rows/${n}/decision`, { json: { choice } });
    setRows((old) => old.map((x) => (x.n === n ? r.row : x)));  // the row stays in place, so it can be undone
    await reload();
    if (choice !== "undo") requestAnimationFrame(() => {
      const next = [...document.querySelectorAll<HTMLElement>("[data-open-row]")].find((x) => Number(x.dataset.openRow) !== n);
      next?.focus();
    });
  }), [act, run.id, reload]);

  const start = () => { localStorage.setItem("unflip:toured", "1"); setOffer(false); if (show !== "changed") setShow("changed"); setTimeout(tour, show === "changed" ? 0 : 500); };
  const repaired = counts.final.REPAIRED ?? 0, back = counts.final.ORIGINAL_RESTORED ?? 0;
  const fixed = [repaired && `repaired ${repaired.toLocaleString("en")}`, back && `put your original back in ${back.toLocaleString("en")}`].filter(Boolean).join(", and ");
  const by = ["new_answer", "rewritten_answer"].includes(run.adapted_column?.toLowerCase() ?? "") ? "Another tool" : "Adaptive Data";
  const mine = counts.final.ACCEPTED_BY_USER ?? 0;
  const pub = run.kind === "demo" && run.filename === "run_c_export.jsonl";  // most of its maths answers lost a line, but still say the same number

  return (
    <section className="py-8">
      {run.kind === "demo" && <p className="mb-4 flex flex-wrap items-center gap-x-4 gap-y-2 text-[15px]">
        {pub
          ? <span>Our finished Adaptive Data run on 300 public rows that other people wrote: maths from <a className="link" href="https://huggingface.co/datasets/openai/gsm8k">GSM8K</a> (MIT), bank questions from <a className="link" href="https://huggingface.co/datasets/PolyAI/banking77">Banking77</a> (CC BY 4.0) and reading questions from <a className="link" href="https://huggingface.co/datasets/databricks/databricks-dolly-15k">Dolly 15k</a> (CC BY-SA 3.0). A changed answer is not always a worse one. This copy is yours to try.</span>
          : <span>This is our own finished Adaptive Data run. Try anything, this copy is yours.</span>}
        <button className="btn btn-side" onClick={start}>Take the 60-second tour</button></p>}
      {offer && <div role="region" aria-label="Tour" className="fixed inset-x-3 bottom-3 z-40 mx-auto max-w-md rounded-2xl bg-ink p-4 text-card shadow-xl">
        <p className="font-semibold">New here? Six short stops show how this works.</p>
        <div className="mt-3 flex gap-3"><button className="btn bg-card text-ink" onClick={start}>Show me</button>
          <button className="btn border border-card" onClick={() => { localStorage.setItem("unflip:toured", "1"); setOffer(false); }}>No thanks</button></div></div>}
      <div data-tour="headline"><Title>
        {by} rewrote {plural(counts.total, "answer")}.{" "}
        {counts.changed ? <span className="text-coral">{counts.changed.toLocaleString("en")} {pub ? "lost or changed a part that matters." : `no longer ${counts.changed === 1 ? "says" : "say"} the same thing.`}</span>
          : need ? "None clearly changed, but some need a look." : <span className="text-green">No change was found.</span>}
      </Title>
      <p className="mt-4 max-w-3xl text-lg">
        {counts.changed > 0 && "Train on that file and your model learns the changed answers. "}
        Unflip compared every new answer with your original{fixed && `, ${fixed}`}.{" "}
        {need ? <strong>{need.toLocaleString("en")} unclear {need === 1 ? "row needs" : "rows need"} you.</strong> : "The clean file is ready to use."}
      </p></div>
      {pub && <p className="mt-3 max-w-3xl">All 100 maths answers lost their last line, such as <code>#### 76</code>. The final number is still in the text in 98 of them, but a script that looks for that line finds nothing. In the bank questions, 20 of 100 labels changed.</p>}
      {mine > 0 && <p className="mt-3">You chose the new answer in {plural(mine, "row")}.</p>}
      {run.partial && <p className="mt-4 rounded-xl bg-amber-pale px-4 py-3">Adaption stopped before the end, so this result covers only the rows that came back.</p>}
      {need > 0 && <p className="mt-3 max-w-2xl">Until you decide, the clean file holds your original answer in {need === 1 ? "that row" : "those rows"}.</p>}

      <Downloads run={run} />
      <Scores run={run} />

      <div className="mt-10"><h2 className="sr-only">All rows</h2><Tiles tiles={tiles} /></div>

      <h2 className="mt-10 text-2xl font-bold">Look at the rows</h2>
      <div className="mt-4 flex flex-wrap gap-2" role="group" aria-label="Which rows to show">
        {FILTERS.map(([k, label]) => <button key={k} aria-pressed={show === k} onClick={() => setShow(k)}
          className={`min-h-11 rounded-full border-[1.5px] border-ink px-4 font-semibold ${show === k ? "bg-ink text-card" : "bg-card"}`}>{label}{k === "you" && need ? ` (${need})` : ""}</button>)}
      </div>
      <Problem text={act.error ?? more.error ?? trouble} />
      <p className="mt-4 text-[15px]" role="status">{plural(total, "row")}{show === "you" && need > 0 && <span className="hidden sm:inline">. On a keyboard, press 1 to keep the original, 2 to use the new answer, U to undo.</span>}</p>
      <ol className="mt-3 grid grid-cols-1 gap-5">{rows.map((r, i) => <RowCard key={r.n} row={r} first={i === 0} decide={decide} busy={act.busy} run={run} />)}</ol>
      {rows.length < total && <button className="btn btn-side mt-5" disabled={more.busy} onClick={() => more.run(() => load(show, rows.length))}>Show more rows</button>}

      <Agents run={run} />
      {events.length > 0 && <details className="mt-6"><summary className="link min-h-11 content-center">Activity in this run</summary><div className="mt-3"><Feed events={events} /></div></details>}
      <SendBack run={run} reload={reload} />
      <Remove run={run} go={go} />
    </section>
  );
}

function Downloads({ run }: { run: RunT }) {
  const at = (f: string) => `/api/runs/${run.id}/files/${f}`;
  return <div className="mt-7">
    <div className="flex flex-col gap-3 sm:flex-row sm:flex-wrap">
      <a className="btn btn-main text-lg" href={at("clean.jsonl")} download>Download clean file</a>
      <a className="btn btn-side" href={at("report.json")} download>Report</a>
      <a className="btn btn-side" data-tour="verify" href={at("unflip.zip")} download>Everything, with verify.py</a>
      <a className="btn btn-side" href={at("clean.csv")} download>Clean file as CSV</a>
    </div>
    <p className="mt-3 max-w-3xl text-[15px] text-soft">The clean file is JSONL and exact. In the CSV, cells that a spreadsheet could run as a formula get a leading apostrophe.</p>
  </div>;
}

function Scores({ run }: { run: RunT }) {
  const q = run.quality, m = run.missing;
  return <div className="mt-6 grid max-w-3xl gap-3">
    {q?.score_before != null && q.score_after != null && <p className="card p-4">Adaption's own quality score went from <strong>{q.score_before}</strong> to <strong>{q.score_after}</strong> out of 10, while <strong>{run.counts.changed} of {run.counts.total}</strong> answers changed. The score measures quality. This measures whether your answers stayed the same.</p>}
    {m && (m.exact_duplicate_removed > 0 || m.missing_no_duplicate_found > 0) && <p className="card p-4">You sent {plural(m.original_rows, "row")} and {m.returned_rows.toLocaleString("en")} came back.
      {m.exact_duplicate_removed > 0 && ` ${plural(m.exact_duplicate_removed, "was an exact duplicate that was", "were exact duplicates that were")} removed.`}
      {m.missing_no_duplicate_found > 0 && ` ${m.missing_no_duplicate_found.toLocaleString("en")} did not come back, and we found no duplicate that explains it.`}</p>}
    <p className="text-[15px] text-soft">Changed does not mean wrong. Sometimes the new answer corrects the old one, so you have the last word on every row.</p>
  </div>;
}

const SAID: Record<string, string> = { same: "the same", detail: "the same answer, but a side detail differs", changed: "changed", cannot_tell: "cannot tell", void: "not counted, because it quoted words that are not in the text", unavailable: "no answer", unusable: "no usable answer" };

function RowCard({ row, first, decide, busy, run }: { row: RowT; first: boolean; busy: boolean; run: RunT; decide: (n: number, c: "original" | "new" | "undo") => void }) {
  const bad = row.fields.filter((f) => f.state !== "KEPT"), open = row.state === "NEEDS_YOU";
  const label = (name: string) => run.contract?.protected.find((p) => p.name === name)?.plain_label ?? name;
  const keys = (e: React.KeyboardEvent) => {
    if (busy || e.ctrlKey || e.metaKey || e.altKey) return;
    if (e.key === "1") decide(row.n, "original"); else if (e.key === "2") decide(row.n, "new"); else if (e.key.toLowerCase() === "u" && row.can_undo) decide(row.n, "undo"); else return;
    e.preventDefault();
  };
  const tag = (name: string) => (first ? { "data-tour": name } : {});
  return (
    <li className="card p-4 sm:p-5" tabIndex={0} onKeyDown={keys} aria-label={`Row ${row.n}, ${STATES[row.state]?.word}`} {...(open ? { "data-open-row": row.n } : {})} {...tag("row")}>
      <div className="flex flex-wrap items-center gap-2"><strong>Row {row.n}</strong><Badge state={row.code_result} />{row.state !== row.code_result && <><span aria-hidden>→</span><Badge state={row.state} /></>}</div>
      {row.prompt && <p className="mt-3 line-clamp-4 text-[15px] whitespace-pre-wrap text-soft">{row.prompt}</p>}
      <div className="mt-4 grid gap-4 md:grid-cols-2">
        <div className="min-w-0"><h3 className="mb-1 font-bold">Original answer</h3><div tabIndex={0} role="region" aria-label="Original answer" className="max-h-72 overflow-y-auto"><Diff from={row.original} to={row.adapted} side="old" values={bad.map((f) => f.original)} /></div></div>
        <div className="min-w-0"><h3 className="mb-1 font-bold">New answer</h3><div tabIndex={0} role="region" aria-label="New answer" className="max-h-72 overflow-y-auto"><Diff from={row.original} to={row.adapted} side="new" values={bad.map((f) => f.adapted)} /></div></div>
      </div>
      <div className="mt-4 grid gap-2 border-t border-line pt-4 text-[15px]">
        <div {...tag("caught")}>
          {bad.length > 0 ? <ul>{bad.map((f) => <li key={f.field} className="break-words"><strong>{label(f.field)}:</strong> was “{f.original}”, now “{f.adapted}”</li>)}</ul> : <p>{row.state === "KEPT" ? "Every protected part is the same." : "Code could not settle this row."}</p>}
          {row.votes.filter((v) => v.judge !== "investigate").map((v) => <p key={v.judge}>{v.judge === "judge_a" ? "Judge A" : "Judge B"}{v.model ? ` (${v.model})` : ""} says: {SAID[v.verdict] ?? v.verdict}.{v.adapted_quote ? ` It points to “${v.adapted_quote}”.` : ""}</p>)}
          {row.votes.filter((v) => v.judge === "investigate").map((v) => <div key="investigate" className="mt-2"><p>Investigator{v.model ? ` (${v.model})` : ""} says: {SAID[v.verdict] ?? v.verdict}. {v.why}</p>
            {!!v.steps?.length && <details><summary className="link min-h-11 content-center">The {plural(v.steps.length, "check")} it chose</summary><ol className="ml-5 list-decimal">{v.steps.map((s, i) => <li key={i}>{TOOL[s.tool] ?? s.tool}{s.text ? ` “${s.text}”` : ""}{s.why ? `: ${s.why}` : ""}</li>)}</ol></details>}</div>)}
          {row.note && !/^(judges|investigator):/.test(row.note) && <p>{row.note}</p>}
        </div>
        <div {...tag("repaired")}>
          {row.state === "REPAIRED" && <details open={first}><summary className="link min-h-11 content-center font-semibold">Repaired. Code and both judges checked it again</summary><p className="mt-1 rounded-lg bg-green-pale p-3 font-mono text-[14px] break-words whitespace-pre-wrap">{row.clean}</p></details>}
          {row.state === "ORIGINAL_RESTORED" && <p>{row.decided_by === "person" ? "You kept the original answer." : row.tries.length && !row.tries.some((t) => t.judges === "same") ? `The repair did not pass after ${plural(row.tries.length, "try", "tries")}, so your original answer is back.` : "Your original answer is back in the clean file."}</p>}
        </div>
      </div>
      <div className="mt-3 flex flex-wrap gap-3">
        {row.can_undo ? <button className="btn btn-side" disabled={busy} onClick={() => decide(row.n, "undo")}>Undo</button> : (open || row.code_result !== "KEPT") && <>
          <button className={`btn ${open ? "btn-main" : "btn-side"}`} disabled={busy} onClick={() => decide(row.n, "original")}>Keep original</button>
          <button className="btn btn-side" disabled={busy} onClick={() => decide(row.n, "new")}>Use new answer</button></>}
      </div>
    </li>
  );
}

const TOOL: Record<string, string> = { numbers: "Compared the numbers", negations: "Looked for “not” and “never”", word_differences: "Listed the words that differ", links: "Compared the links", find: "Searched for" };
const ROLE: Record<string, string> = { investigate: "Investigator", contract: "Suggested what to protect", judge_a: "Judge A", judge_b: "Judge B", repair: "Repaired answers" };

function Agents({ run }: { run: RunT }) {
  return <section className="mt-12" data-tour="agents" aria-labelledby="agents"><h2 id="agents" className="text-2xl font-bold">What the agents did</h2>
    {run.calls.length === 0 ? <p className="mt-3">Nothing. Code settled this run without any AI model.</p> :
      <div className="mt-4 overflow-x-auto" tabIndex={0} role="region" aria-label="Agent calls"><table className="w-full min-w-[640px] text-left text-[15px]">
        <thead><tr className="border-b-2 border-ink">{["Job", "Model", "Calls", "Retries", "Average time", "Tokens in / out", "Cost", "Outcome"].map((h) => <th key={h} scope="col" className="py-2 pr-4">{h}</th>)}</tr></thead>
        <tbody>{run.calls.map((c) => <tr key={c.role + c.model + c.prompt_version} className="border-b border-line align-top">
          <th scope="row" className="py-2 pr-4 font-semibold">{ROLE[c.role]}</th><td className="py-2 pr-4 font-mono text-[13px]">{c.model}<br />{c.prompt_version}</td><td className="py-2 pr-4">{c.calls}</td><td className="py-2 pr-4">{c.retries}</td>
          <td className="py-2 pr-4">{(c.latency_ms / 1000).toFixed(1)} s</td><td className="py-2 pr-4">{c.tokens_in.toLocaleString("en")} / {c.tokens_out.toLocaleString("en")}</td>
          <td className="py-2 pr-4">{c.cost == null ? "not reported" : c.cost}</td><td className="py-2 pr-4">{Object.entries(c.outcomes).map(([o, n]) => `${n} ${o}`).join(", ")}</td></tr>)}</tbody></table></div>}
    <p className="mt-3 max-w-3xl text-[15px] text-soft">Agents only suggest. Code checks every repair, two judges must agree before a row they read counts as kept, an investigator then tries to prove them wrong, and everything else comes to you.</p>
  </section>;
}

function SendBack({ run, reload }: { run: RunT; reload: () => Promise<void> }) {
  const [key, setKey] = useState(""), act = useAction();
  return <section className="mt-12" aria-labelledby="send"><h2 id="send" className="text-2xl font-bold">Send to Adaption</h2>
    <p className="mt-2 max-w-2xl">Store the clean file in your Adaption account exactly as it is, ready to train with AutoScientist. Nothing is rewritten a second time.</p>
    {run.sent_back ? <p role="status" className="mt-4 rounded-xl bg-green-pale px-4 py-3">Sent. The new dataset is <span className="font-mono break-all">{run.sent_back.dataset_id}</span></p> :
      <form className="mt-4 flex max-w-2xl flex-col gap-3 sm:flex-row sm:items-end" onSubmit={(e) => { e.preventDefault(); act.run(async () => { await api(`/runs/${run.id}/send-back`, { json: { api_key: key } }); setKey(""); await reload(); }); }}>
        <label className="grid flex-1 gap-1"><strong>Your Adaption key</strong><span className="text-[15px]">Used once and never saved.</span>
          <input type="password" autoComplete="off" value={key} onChange={(e) => setKey(e.target.value.trim())} className="min-h-12 rounded-lg border-[1.5px] border-ink bg-card px-3 font-mono" /></label>
        <button className="btn btn-side" disabled={!key || act.busy}>{act.busy ? "Sending…" : "Send clean file"}</button></form>}
    <Problem text={act.error} /></section>;
}

function Remove({ run, go }: { run: RunT; go: (id: string | null) => void }) {
  const [sure, setSure] = useState(false), act = useAction();
  return <section className="mt-12 border-t border-line pt-6"><p className="text-[15px]">Anyone with this page's link can open it. {run.expires_at && `It is deleted on ${new Date(run.expires_at).toLocaleString("en", { dateStyle: "medium", timeStyle: "short" })}.`}</p>
    {!sure ? <button className="btn btn-side mt-3" onClick={() => setSure(true)}>Delete now</button> :
      <div className="mt-3 flex flex-wrap items-center gap-3"><span>This cannot be undone.</span>
        <button className="btn bg-coral text-white" autoFocus disabled={act.busy} onClick={() => act.run(async () => { await api(`/runs/${run.id}`, { method: "DELETE" }); localStorage.removeItem("unflip:last"); go(null); })}>Delete this run</button>
        <button className="btn btn-side" onClick={() => setSure(false)}>Keep it</button></div>}
    <Problem text={act.error} /></section>;
}
