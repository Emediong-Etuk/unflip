import { useEffect, useRef, useState } from "react";
import { motion, useReducedMotion } from "motion/react";
import { api, type ConfigT } from "./api";
import { Problem, useAction } from "./bits";

// The same real row that the server sends, so that nothing changes on the page when it answers. A test compares the two.
const EXAMPLE = {
  "question": "Check the invoice total. Claimed total: $5,304.67",
  "original": "CORRECT",
  "adapted": "VERDICT: INCORRECT\nCORRECT_VALUE: $4,852.41\nREASON: The subtotal of $4,411.29 plus 10% tax equals $4,852.41, not the claimed total of $5,304.67.",
  "source": "https://github.com/Emediong-Etuk/unflip/blob/main/evidence/run_a/export.jsonl"
};

export default function Landing({ config, go }: { config: ConfigT | null; go: (id: string | null) => void }) {
  const last = localStorage.getItem("unflip:last");
  const demo = useAction();
  const openDemo = (example: "own" | "real") => demo.run(async () => go((await api<{ id: string }>(`/demo?example=${example}`, { method: "POST" })).id));
  return (
    <>
      <section className="grid items-center gap-10 pt-6 pb-12 lg:grid-cols-[1.05fr_1fr] lg:pt-14">
        <div>
          <h1 className="text-[2.6rem] leading-[1.02] font-extrabold tracking-tight sm:text-6xl">Did your answers survive the upgrade?</h1>
          <p className="mt-5 max-w-xl text-lg">Adaptive Data writes a new answer for every row. Unflip finds the ones that changed and puts them right.</p>
          <div className="mt-7 flex flex-col gap-3 sm:flex-row sm:flex-wrap">
            <button className="btn btn-main" disabled={demo.busy || !config?.demo} onClick={() => openDemo("own")}>{demo.busy ? "Opening…" : "See a real result"}</button>
            <a className="btn btn-side" href="#check">Check my file</a>
            <a className="btn btn-side" href="#live">Run it live</a>
          </div>
          {config?.demo_real && <p className="mt-4"><button className="link min-h-11 text-left" disabled={demo.busy} onClick={() => openDemo("real")}>Or open a run on public data that other people wrote</button></p>}
          {config && !config.demo && <p className="mt-3 text-[15px] text-soft">The finished real result is not published yet.</p>}
          <Problem text={demo.error} />
          {last && <p className="mt-4"><a className="link" href={`/r/${last}`} onClick={(e) => { e.preventDefault(); go(last); }}>Go back to your last check</a></p>}
        </div>
        <Hero row={config?.numbers?.hero ?? EXAMPLE} />
      </section>
      <CheckFile config={config} go={go} />
      <LiveRun config={config} go={go} />
      <Numbers config={config} />
      {config && (config.videos.pitch || config.videos.walkthrough) && (
        <section className="mt-16" aria-labelledby="videos">
          <h2 id="videos" className="text-3xl font-bold">Watch</h2>
          <div className="mt-5 grid gap-6 md:grid-cols-2">
            {config.videos.pitch && <Video name="pitch" title="Why this exists, in about a minute" />}
            {config.videos.walkthrough && <Video name="walkthrough" title="How it works, in under three minutes" />}
          </div>
        </section>
      )}
    </>
  );
}

function Video({ name, title }: { name: string; title: string }) {
  return <figure><video controls preload="metadata" playsInline className="w-full rounded-xl border border-line bg-ink" poster={`/videos/${name}.jpg`}>
    <source src={`/videos/${name}.mp4`} type="video/mp4" /><track kind="captions" src={`/videos/${name}.vtt`} srcLang="en" label="English" />
  </video><figcaption className="mt-2 font-semibold">{title}</figcaption></figure>;
}

/** The label is on the left. The new answer types out, the label turns over, then Unflip turns it back. */
function Hero({ row }: { row: typeof EXAMPLE }) {
  const still = useReducedMotion();
  const text = row.adapted.length > 230 ? row.adapted.slice(0, 230) + "…" : row.adapted;
  const [shown, setShown] = useState(0), [side, setSide] = useState<"kept" | "lost" | "back">("kept");
  useEffect(() => {
    if (still) { setShown(text.length); setSide("back"); return; }
    setShown(0); setSide("kept");
    const typing = setInterval(() => setShown((n) => Math.min(text.length, n + 4)), 30);
    const typed = 700 + (text.length / 4) * 30;
    const a = setTimeout(() => setSide("lost"), typed), b = setTimeout(() => setSide("back"), typed + 2200);
    return () => { clearInterval(typing); clearTimeout(a); clearTimeout(b); };
  }, [text, still]);
  const card = { kept: ["Your answer", "bg-card text-ink border-ink"], lost: ["Gone from the new answer", "bg-coral text-white border-coral"], back: ["Put back by Unflip", "bg-green text-white border-green"] }[side];
  return (
    <figure className="card p-5 sm:p-6" aria-label={`Example. The original answer was ${row.original}. The new answer no longer gives it. Unflip puts it back.`}>
      <div aria-hidden>
        <p className="text-[15px] text-soft">{row.question}</p>
        <div className="mt-4 grid gap-4 sm:grid-cols-[minmax(0,10.5rem)_1fr]">
          <div style={{ perspective: 700 }}>
            <motion.div key={side} initial={side === "kept" ? false : { rotateY: 90 }} animate={{ rotateY: 0 }} transition={{ duration: 0.28 }}
              className={`flex min-h-28 flex-col justify-between rounded-xl border-2 p-3 ${card[1]}`}>
              <span className="text-sm font-semibold">{card[0]}</span>
              <span className={`font-display text-2xl font-bold break-words ${side === "lost" ? "line-through" : ""}`}>{row.original}</span>
            </motion.div>
          </div>
          <p className="min-h-44 rounded-xl bg-paper p-3 text-[15px] leading-relaxed"><strong className="block text-sm">New answer</strong>{text.slice(0, shown)}</p>
        </div>
      </div>
      <figcaption className="mt-3 text-sm text-soft"><a className="link" href={row.source}>A real row from our own Adaptive Data run</a></figcaption>
    </figure>
  );
}

function CheckFile({ config, go }: { config: ConfigT | null; go: (id: string) => void }) {
  const input = useRef<HTMLInputElement>(null), [over, setOver] = useState(false), [codeOnly, setCodeOnly] = useState(false);
  const act = useAction();
  const send = (file?: File | null) => file && act.run(async () => {
    if (file.size > 20 * 1024 * 1024) throw new Error("This file is over 20 MB, the limit on the public site.");
    const form = new FormData();
    form.append("file", file);
    form.append("code_only", String(codeOnly || !config)); // before the choice is on screen, nothing goes to a model
    go((await api<{ id: string }>("/runs", { form })).id);
  });
  return (
    <section id="check" className="scroll-mt-6" aria-labelledby="check-title">
      <div onDragOver={(e) => { e.preventDefault(); setOver(true); }} onDragLeave={() => setOver(false)}
        onDrop={(e) => { e.preventDefault(); setOver(false); send(e.dataTransfer.files[0]); }}
        className={`rounded-2xl border-2 border-dashed p-6 sm:p-9 ${over ? "border-green bg-green-pale" : "border-ink bg-card"}`}>
        <h2 id="check-title" className="text-3xl font-bold">Check my file</h2>
        <p className="mt-2 max-w-2xl">Drop the file you downloaded from Adaption. CSV, JSON, JSONL, Parquet and .tar.gz all work, up to 20 MB and 10,000 rows. No account and no key.</p>
        <input ref={input} type="file" className="sr-only" tabIndex={-1} aria-label="Adaption export file" accept=".csv,.json,.jsonl,.parquet,.gz,.tgz,.tar"
          onChange={(e) => { send(e.target.files?.[0]); e.target.value = ""; }} />
        <button className="btn btn-main mt-5" disabled={act.busy} onClick={() => input.current?.click()}>{act.busy ? "Reading your file…" : "Choose a file"}</button>
        <Problem text={act.error} />
        {config?.agents ? (
          <label className="mt-6 flex max-w-2xl gap-3 border-t border-line pt-5">
            <input type="checkbox" className="mt-1 size-6 shrink-0 accent-ink" checked={codeOnly} onChange={(e) => setCodeOnly(e.target.checked)} />
            <span><strong>Use code only and send nothing to an AI model.</strong> Otherwise up to 30 original rows, and rows that code cannot settle or needs to repair, go to models hosted by Adaption.</span>
          </label>
        ) : <p className="mt-6 border-t border-line pt-5">{config ? "This server uses code only, so nothing you add is sent to an AI model."
          : "The choice about AI models is loading. Until it is here, files are checked by code only and nothing is sent to an AI model."}</p>}
        <p className="mt-3 text-[15px] text-soft">Your file is deleted after {config?.keep_hours ?? 24} hours, or at once when you press Delete now. Your original file is never changed.</p>
      </div>
    </section>
  );
}

function LiveRun({ config, go }: { config: ConfigT | null; go: (id: string) => void }) {
  const [file, setFile] = useState<File | null>(null), [key, setKey] = useState("");
  const act = useAction();
  const live = config?.live, open = !!key || (!!live?.available && live.left > 0 && !live.wait_minutes);
  const start = () => act.run(async () => {
    let r: { id: string };
    if (file) {
      const form = new FormData();
      form.append("file", file);
      form.append("api_key", key);
      r = await api("/live-file", { form });
    } else r = await api("/live", { json: { api_key: key || null } });
    setKey("");
    go(r.id);
  });
  return (
    <section id="live" className="mt-14 scroll-mt-6" aria-labelledby="live-title">
      <h2 id="live-title" className="text-3xl font-bold">Run it live</h2>
      <p className="mt-2 max-w-2xl">Unflip sends {live?.rows ?? 20} sample rows through Adaptive Data on our key, waits for the new answers, then checks them. It takes a few minutes, and you can leave and come back.</p>
      {config && !live?.available && <p className="mt-3 font-semibold">Our key is not switched on for this server. Use your own key below.</p>}
      {live?.available && !!live.wait_minutes && <p className="mt-3 font-semibold">Adaption limits how many runs our account can start each hour. Try again in about {live.wait_minutes} min, use your own key, or open the finished real result.</p>}
      {live?.available && !live.wait_minutes && live.left <= 0 && <p className="mt-3 font-semibold">The shared live runs are used up. Open the finished real result, or use your own key.</p>}
      <details className="mt-4 max-w-2xl">
        <summary className="link min-h-11 content-center">Use my own rows or my own Adaption key</summary>
        <div className="card mt-2 grid gap-5 p-5">
          <label className="grid gap-1"><strong>Rows that have not been adapted yet</strong>
            <span className="text-[15px]">Two columns, prompt and completion. Up to 20 rows on our key, or 300 on yours.</span>
            <input type="file" accept=".csv,.json,.jsonl,.parquet" className="mt-1 max-w-full" onChange={(e) => setFile(e.target.files?.[0] ?? null)} /></label>
          <label className="grid gap-1"><strong>Adaption key</strong>
            <span className="text-[15px]">Kept in memory for this run only and never saved. The run uses your credits.</span>
            <input type="password" autoComplete="off" value={key} onChange={(e) => setKey(e.target.value.trim())} className="min-h-12 rounded-lg border-[1.5px] border-ink bg-paper px-3 font-mono" /></label>
        </div>
      </details>
      <button className="btn btn-side mt-4" disabled={act.busy || !open} onClick={start}>{act.busy ? "Starting…" : file ? "Run my rows live" : "Run 20 rows live"}</button>
      <Problem text={act.error} />
    </section>
  );
}

function Numbers({ config }: { config: ConfigT | null }) {
  return (
    <section className="mt-16" aria-labelledby="numbers">
      <h2 id="numbers" className="text-3xl font-bold">How often does this happen?</h2>
      {config?.numbers && <dl className="mt-6 grid gap-x-8 gap-y-7 sm:grid-cols-2 lg:grid-cols-3">
        {config.numbers.headline.map((n) => <div key={n.label}>
          <dt className="sr-only">{n.label}</dt>
          <dd><span className="font-display text-5xl font-bold">{n.value}</span><span className="mt-1 block max-w-64">{n.label}</span><a className="link text-[15px]" href={n.href}>See the file this comes from</a></dd>
        </div>)}
      </dl>}
      <blockquote className="mt-8 border-l-4 border-coral pl-5">
        <p className="max-w-3xl text-xl">In another builder's published audit of a 5,000-row run, 1,308 verdicts flipped and 33 rows passed every check, although the instructions said not to change them.</p>
        <footer className="mt-2 text-[15px]"><a className="link" href="https://github.com/Padmini-Matam/numeric-fact-checker/blob/main/reports/adaptive_data_audit.md">Padmini Matam, numeric-fact-checker</a>, their own measurement</footer>
      </blockquote>
      <p className="mt-6 max-w-3xl">It varies a lot. In our run every one-word label survived and every link in the store answers was lost. In the audit above, labels were hit hardest. A changed answer is not always a wrong one, so you decide.</p>
    </section>
  );
}
