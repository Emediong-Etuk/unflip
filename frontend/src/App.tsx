import { useCallback, useEffect, useRef, useState } from "react";
import { api, ApiError, follow, type ConfigT, type EventT, type RunT } from "./api";
import { Problem, Title } from "./bits";
import Landing from "./Landing";
import { Ask, Confirm } from "./Confirm";
import Checking from "./Checking";
import Result from "./Result";

const idFromPath = () => location.pathname.match(/^\/r\/([0-9a-f]{32})$/)?.[1] ?? null;

export default function App() {
  const [id, setId] = useState(idFromPath);
  const [config, setConfig] = useState<ConfigT | null>(null);
  useEffect(() => {
    const back = () => setId(idFromPath());
    addEventListener("popstate", back);
    api<ConfigT>("/config").then(setConfig).catch(() => setConfig(null));
    return () => removeEventListener("popstate", back);
  }, []);
  const go = useCallback((next: string | null) => {
    history.pushState(null, "", next ? `/r/${next}` : "/");
    if (next) localStorage.setItem("unflip:last", next);
    setId(next);
  }, []);
  return (
    <div className="mx-auto max-w-5xl px-4 pb-20 sm:px-8">
      <a href="#main" className="sr-only focus:not-sr-only">Skip to the content</a>
      <header className="flex items-center justify-between py-5">
        <a href="/" onClick={(e) => { e.preventDefault(); go(null); }} className="font-display flex min-h-11 items-center text-2xl font-bold tracking-tight">
          un<span className="text-coral">flip</span>
        </a>
        <a className="link flex min-h-11 items-center text-[15px]" href="https://github.com/Emediong-Etuk/unflip">Source code</a>
      </header>
      <main id="main">{id ? <RunPage key={id} id={id} go={go} /> : <Landing config={config} go={go} />}</main>
      <footer className="mt-20 border-t border-line pt-6 text-[15px] text-soft">
        Unflip checks that answers stayed the same. It does not check that they were right to begin with. It is an independent project and is not made by Adaption.
      </footer>
    </div>
  );
}

function RunPage({ id, go }: { id: string; go: (id: string | null) => void }) {
  const [run, setRun] = useState<RunT | null>(null), [events, setEvents] = useState<EventT[]>([]), [gone, setGone] = useState<string | null>(null);
  const [round, setRound] = useState(0);
  const latest = useRef(0);
  const load = useCallback(async () => {
    const mine = ++latest.current;
    try {
      const r = await api<RunT>(`/runs/${id}`);
      if (mine === latest.current) setRun(r);
    } catch (e) {
      if ((e as ApiError).status === 404) { setGone((e as Error).message); localStorage.removeItem("unflip:last"); }
    }
  }, [id]);
  useEffect(() => {
    load();
    return follow(id, (u) => {
      if (u.events.length) setEvents((old) => [...old, ...u.events.filter((e) => !old.some((o) => o.id === e.id))]);
      load();
    });
  }, [id, load, round]);

  if (gone) return <section className="py-10"><Title>This run is gone</Title><p className="mt-4">{gone}</p>
    <button className="btn btn-main mt-6" onClick={() => go(null)}>Check a file</button></section>;
  if (!run) return <p className="py-16" role="status">Opening your run…</p>;
  const next = () => { load(); setRound((r) => r + 1); };
  if (run.state === "failed") return <section className="py-10"><Title>This run stopped</Title><Problem text={run.error} />
    <button className="btn btn-main mt-6" onClick={() => go(null)}>Start again</button></section>;
  if (run.state === "needs_input") return <Ask run={run} next={next} />;
  if (run.state === "contract_ready") return <Confirm run={run} next={next} />;
  if (run.state === "review" || run.state === "done") return <Result run={run} events={events} reload={load} go={go} />;
  return <Checking run={run} events={events} />;
}
