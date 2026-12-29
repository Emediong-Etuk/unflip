import { memo, useEffect, useState } from "react";
import { api, type EventT, type RunT } from "./api";
import { plural, Title } from "./bits";

const GLYPH: Record<string, string> = { k: "✓", c: "≠", l: "∅", u: "?", r: "↺", o: "↺", a: "✓", y: "!", ".": "" };
const RANK = ".kaoruylc";

/** Large files share tiles. A shared tile shows the row that most needs attention. */
export const Tiles = memo(function Tiles({ tiles }: { tiles: string }) {
  const per = Math.max(1, Math.ceil(tiles.length / 600)), cells: string[] = [];
  for (let i = 0; i < tiles.length; i += per) cells.push([...tiles.slice(i, i + per)].reduce((a, b) => (RANK.indexOf(b) > RANK.indexOf(a) ? b : a), "."));
  return <div>
    <div aria-hidden className="grid grid-cols-[repeat(auto-fill,minmax(17px,1fr))] gap-[3px]">
      {cells.map((c, i) => <span key={i + c} className={`tile ${c === "." ? "" : `on t-${c}`}`}>{GLYPH[c]}</span>)}
    </div>
    <p className="mt-3 text-[15px] text-soft">{per > 1 ? `Each tile is ${per} rows. ` : "Each tile is one row. "}<span className="whitespace-nowrap">✓ kept</span>, <span className="whitespace-nowrap">≠ changed</span>, <span className="whitespace-nowrap">∅ lost</span>, <span className="whitespace-nowrap">? unsure</span>, <span className="whitespace-nowrap">↺ repaired or put back</span>, <span className="whitespace-nowrap">! needs you</span></p>
  </div>;
});

const HEADING: Record<string, string> = {
  adapting: "Adaption is writing new answers", uploaded: "Reading your rows", checking: "Checking every row", judging: "Two judges are reading the unclear rows", repairing: "Putting answers back",
};

export default function Checking({ run, events }: { run: RunT; events: EventT[] }) {
  const [tiles, setTiles] = useState("");
  useEffect(() => { if (run.total) api<{ tiles: string }>(`/runs/${run.id}/tiles`).then((t) => setTiles(t.tiles)).catch(() => {}); }, [run]);
  const f = run.counts.found, done = Object.values(run.counts.final).reduce((a, b) => a + b, 0);
  const live = run.live;
  return (
    <section className="py-8">
      <Title key={run.state}>{HEADING[run.state] ?? "Working"}</Title>
      <p className="mt-4 max-w-2xl text-lg">
        {run.state === "adapting" ? <>{live?.minutes ? `Adaption estimates about ${plural(Math.max(1, Math.round(live.minutes)), "minute")}` : `Sending ${live?.rows} rows`}{live?.percent != null ? `, ${live.percent}% done` : ""}. You can close this page. This link brings you back.</>
          : run.total ? `${done.toLocaleString("en")} of ${plural(run.total, "row")} settled. You can close this page. This link brings you back.` : "One moment."}
      </p>
      {live?.dataset_id && <p className="mt-2 font-mono text-sm break-all">Adaption dataset {live.dataset_id}</p>}
      {run.waiting && <p role="status" className="mt-4 rounded-xl bg-amber-pale px-4 py-3">{run.waiting.text} Your progress is saved.</p>}
      <div className="mt-7 grid gap-8 lg:grid-cols-[1.4fr_1fr]">
        <div>
          {run.state !== "adapting" && <dl className="mb-6 grid grid-cols-4 gap-2 text-center">
            {[["Kept", f.KEPT, "text-green"], ["Changed", f.CHANGED, "text-coral"], ["Lost", f.LOST, "text-coral"], ["Unsure", f.UNSURE, ""]].map(([label, n, tone]) =>
              <div key={label as string} className="flex flex-col-reverse"><dt className="text-[15px]">{label}</dt><dd className={`font-display text-3xl font-bold sm:text-4xl ${tone}`}>{(n as number) ?? 0}</dd></div>)}
          </dl>}
          {tiles && <Tiles tiles={tiles} />}
        </div>
        <Feed events={events} />
      </div>
    </section>
  );
}

export function Feed({ events }: { events: EventT[] }) {
  return <div><h2 className="text-xl font-bold">What is happening</h2>
    <ol className="mt-3 flex max-h-96 flex-col gap-2 overflow-y-auto" tabIndex={0} aria-label="Activity" role="log" aria-live="polite">
      {events.slice(-60).map((e) => <li key={e.id} className="border-l-2 border-line pl-3 text-[15px]">{e.text}</li>)}
    </ol></div>;
}
