import { useEffect, useRef, useState, type ReactNode } from "react";

export const STATES: Record<string, { word: string; icon: string; tone: string }> = {
  KEPT: { word: "Kept", icon: "✓", tone: "bg-green text-white" },
  CHANGED: { word: "Changed", icon: "≠", tone: "bg-coral text-white" },
  LOST: { word: "Lost", icon: "∅", tone: "bg-coral text-white" },
  UNSURE: { word: "Unsure", icon: "?", tone: "bg-amber-pale text-ink" },
  REPAIRED: { word: "Repaired", icon: "↺", tone: "bg-green-pale text-green" },
  ORIGINAL_RESTORED: { word: "Original answer is back", icon: "↺", tone: "bg-green-pale text-green" },
  ACCEPTED_BY_USER: { word: "You kept the new answer", icon: "✓", tone: "bg-green-pale text-green" },
  NEEDS_YOU: { word: "Needs you", icon: "!", tone: "bg-amber-pale text-ink" },
};

export function Badge({ state }: { state: string }) {
  const s = STATES[state] ?? { word: state, icon: "·", tone: "bg-line text-ink" };
  return <span className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-sm font-semibold ${s.tone}`}><span aria-hidden>{s.icon}</span>{s.word}</span>;
}

/** Each new screen moves focus to its heading, so keyboard and screen reader users know the page changed. */
export function Title({ children, className = "" }: { children: ReactNode; className?: string }) {
  const ref = useRef<HTMLHeadingElement>(null);
  useEffect(() => { ref.current?.focus({ preventScroll: true }); window.scrollTo(0, 0); }, []);
  return <h1 ref={ref} tabIndex={-1} className={`text-3xl leading-[1.08] font-bold tracking-tight sm:text-5xl ${className}`}>{children}</h1>;
}

export function Problem({ text }: { text: string | null }) {
  return <div role="alert">{text && <p className="mt-4 rounded-xl border-l-4 border-coral bg-coral-pale px-4 py-3">{text}</p>}</div>;
}

export const plural = (n: number, one: string, many = one + "s") => `${n.toLocaleString("en")} ${n === 1 ? one : many}`;

/** Runs an action once at a time and keeps its error message. */
export function useAction() {
  const [busy, setBusy] = useState(false), [error, setError] = useState<string | null>(null);
  const run = async (fn: () => Promise<unknown>) => {
    if (busy) return;
    setBusy(true); setError(null);
    try { await fn(); } catch (e) { setError((e as Error).message); } finally { setBusy(false); }
  };
  return { busy, error, run, setError };
}

const words = (s: string) => s.match(/\s+|[^\s]+/g) ?? [];

/** Word-level difference. Very long texts are shown whole, with only the protected values marked. */
export function Diff({ from, to, side, values }: { from: string; to: string; side: "old" | "new"; values: string[] }) {
  const a = words(from), b = words(to), shown = side === "old" ? a : b;
  const tone = side === "old" ? "bg-green-pale decoration-green" : "bg-coral-pale decoration-coral";
  let same: Set<number> | null = null;
  if (a.length * b.length <= 250_000) {
    const t = Array.from({ length: a.length + 1 }, () => new Uint16Array(b.length + 1));
    for (let i = a.length - 1; i >= 0; i--) for (let j = b.length - 1; j >= 0; j--) t[i][j] = a[i] === b[j] ? t[i + 1][j + 1] + 1 : Math.max(t[i + 1][j], t[i][j + 1]);
    same = new Set();
    for (let i = 0, j = 0; i < a.length && j < b.length;) {
      if (a[i] === b[j]) { same.add(side === "old" ? i : j); i++; j++; } else if (t[i + 1][j] >= t[i][j + 1]) i++; else j++;
    }
  }
  const few = same && same.size > shown.length * 0.3;
  const vals = values.flatMap((v) => v.toLowerCase().split(/[\s,]+/)).filter((v) => v.length > 1 || /\d/.test(v));
  const hit = (w: string, i: number) => w.trim() !== "" && (few ? !same!.has(i) : vals.some((v) => w.toLowerCase().includes(v)));
  return <p className="font-mono text-[14px] leading-relaxed break-words whitespace-pre-wrap">
    {shown.length === 0 ? <em>(empty)</em> : shown.map((w, i) => hit(w, i) ? <mark key={i} className={`rounded-sm underline decoration-2 underline-offset-4 ${tone}`}>{w}</mark> : w)}
  </p>;
}
