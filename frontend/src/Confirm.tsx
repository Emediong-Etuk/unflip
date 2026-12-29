import { useRef, useState } from "react";
import { api, type RunT } from "./api";
import { plural, Problem, Title, useAction } from "./bits";

export function Ask({ run, next }: { run: RunT; next: () => void }) {
  const act = useAction(), input = useRef<HTMLInputElement>(null), ask = run.ask;
  if (!ask) return <section className="py-10"><Title>This file could not be used</Title></section>;
  if (ask.type === "original") return (
    <section className="py-8">
      <Title>We need your original answers</Title>
      <p className="mt-4 max-w-2xl text-lg">{ask.text}</p>
      <p className="mt-2 max-w-2xl">Rows are matched by ID, then by the exact question. Order does not matter.</p>
      <input ref={input} type="file" className="sr-only" tabIndex={-1} aria-label="Original file" accept=".csv,.json,.jsonl,.parquet,.gz"
        onChange={(e) => { const f = e.target.files?.[0]; if (f) act.run(async () => { const form = new FormData(); form.append("file", f); await api(`/runs/${run.id}/original`, { form }); next(); }); e.target.value = ""; }} />
      <button className="btn btn-main mt-6" disabled={act.busy} onClick={() => input.current?.click()}>{act.busy ? "Matching rows…" : "Add my original file"}</button>
      <Problem text={act.error} />
    </section>
  );
  return (
    <section className="py-8">
      <Title>{ask.text}</Title>
      <p className="mt-4">More than one column could be it. Pick the one you had already checked.</p>
      <ul className="mt-6 grid gap-3 sm:grid-cols-2">
        {ask.options?.map((o) => <li key={o.column}>
          <button className="card w-full p-5 text-left hover:border-ink" disabled={act.busy}
            onClick={() => act.run(async () => { await api(`/runs/${run.id}/column`, { json: { column: o.column } }); next(); })}>
            <strong className="text-lg">{o.column}</strong>
            {o.samples.map((s, i) => <span key={i} className="mt-1 block truncate font-mono text-sm">{s}</span>)}
          </button></li>)}
      </ul>
      <Problem text={act.error} />
    </section>
  );
}

function Highlight({ text, values }: { text: string; values: string[] }) {
  const find = [...new Set(values.filter(Boolean))].sort((a, b) => b.length - a.length).map((v) => v.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"));
  if (!find.length) return <>{text}</>;
  const parts = text.split(new RegExp(`((?<![A-Za-z0-9_])(?:${find.join("|")})(?![A-Za-z0-9_]))`));
  return <>{parts.map((p, i) => i % 2 ? <mark key={i} className="rounded-sm bg-green-pale font-bold underline decoration-green decoration-2 underline-offset-4">{p}</mark> : p)}</>;
}

const NUMBERS_AND_LINKS = /https?:\/\/[^\s)]+[^\s).,]|[$€£₦₹]?\d[\d,.]*\d%?|\d%?/g;

export function Confirm({ run, next }: { run: RunT; next: () => void }) {
  const fields = run.contract!.protected;
  const [on, setOn] = useState(() => new Set(fields.map((f) => f.name))), [share, setShare] = useState(false);
  const act = useAction();
  const start = () => act.run(async () => { await api(`/runs/${run.id}/confirm`, { json: { protect: [...on], share } }); next(); });
  const main = fields.filter((f) => !f.fallback), rest = fields.filter((f) => f.fallback);
  const Toggle = ({ f }: { f: (typeof fields)[number] }) => (
    <li><label className="card flex min-h-14 items-start gap-3 p-4">
      <input type="checkbox" className="mt-0.5 size-6 shrink-0 accent-green" checked={on.has(f.name)}
        onChange={(e) => setOn((old) => { const s = new Set(old); if (e.target.checked) s.add(f.name); else s.delete(f.name); return s; })} />
      <span><strong className="text-lg">{f.plain_label}</strong>
        {f.allowed_values.length > 0 && <span className="block text-[15px] text-soft">{f.allowed_values.slice(0, 6).join(", ")}{f.allowed_values.length > 6 ? ` and ${f.allowed_values.length - 6} more` : ""}</span>}</span>
    </label></li>
  );
  return (
    <section className="py-8">
      <Title>These should never change</Title>
      <p className="mt-4 max-w-2xl text-lg">{run.contract!.source === "remembered" ? "This file has the same shape as one you checked before, so we kept your choices." : `We read ${plural(run.total ?? 0, "row")} and found the parts that matter.`} Switch off anything that may change.</p>
      {!!run.unmatched && <p className="mt-3 max-w-2xl rounded-xl bg-amber-pale px-4 py-3">{plural(run.unmatched, "row")} had no original answer to compare with, so {run.unmatched === 1 ? "it is" : "they are"} left out.</p>}
      {main.length > 0 && <ul className="mt-6 grid gap-3 sm:grid-cols-2">{main.map((f) => <Toggle key={f.name} f={f} />)}</ul>}
      {main.length > 0 && rest.length > 0 && <h2 className="mt-7 text-xl font-bold">In rows without those</h2>}
      <ul className="mt-3 grid gap-3 sm:grid-cols-3">{rest.map((f) => <Toggle key={f.name} f={f} />)}</ul>
      <button className="btn btn-main mt-7 w-full text-lg sm:w-auto" disabled={act.busy || on.size === 0} onClick={start}>{act.busy ? "Starting…" : "Check my data"}</button>
      <Problem text={act.error} />
      <label className="mt-4 flex max-w-2xl items-start gap-3 text-[15px]"><input type="checkbox" className="mt-0.5 size-5 shrink-0 accent-ink" checked={share} onChange={(e) => setShare(e.target.checked)} />
        <span>Suggest these settings to other people whose files have the same columns and labels. Only the settings above are shared, never your rows. The label words are part of the settings.</span></label>
      <h2 className="mt-10 text-2xl font-bold">In your own rows</h2>
      <ul className="mt-4 grid grid-cols-1 gap-4 lg:grid-cols-3">
        {run.examples?.map((x) => {
          const mainOn = Object.entries(x.values).filter(([k]) => on.has(k)).map(([, v]) => v);
          const values = Object.keys(x.values).length ? mainOn : [...x.answer.matchAll(NUMBERS_AND_LINKS)].map((m) => m[0])
            .filter((v) => v.startsWith("http") ? on.has("links") : on.has("numbers"));
          return <li key={x.n} className="card min-w-0 p-4"><p className="line-clamp-3 text-[15px] text-soft">{x.prompt}</p>
            <p className="mt-3 font-mono text-[14px] break-words whitespace-pre-wrap"><Highlight text={x.answer} values={values} /></p></li>;
        })}
      </ul>
    </section>
  );
}
