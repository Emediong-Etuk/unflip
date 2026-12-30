export type Field = { field: string; state: string; original: string; adapted: string };
export type Vote = { judge: string; model?: string; verdict: string; said?: string; original_quote?: string; adapted_quote?: string; why?: string; steps?: { tool: string; text?: string; why: string }[] };
export type RowT = {
  n: number; prompt: string; original: string; adapted: string; clean: string | null; code_result: string; fields: Field[]; note: string;
  votes: Vote[]; tries: { result: string; judges?: string }[]; state: string; decided_by: string | null; can_undo: boolean;
};
export type Protected = { name: string; plain_label: string; kind: string; allowed_values: string[]; fallback?: boolean };
export type Counts = { found: Record<string, number>; final: Record<string, number>; changed: number; total: number };
export type Call = {
  role: string; model: string; prompt_version: string; calls: number; retries: number; tokens_in: number; tokens_out: number; latency_ms: number;
  cost: number | null; outcomes: Record<string, number>;
};
export type RunT = {
  adapted_column?: string | null;
  id: string; state: string; kind: string; filename: string; code_only: boolean; error: string | null;
  contract: { protected: Protected[]; reason: string; source: string } | null; counts: Counts; calls: Call[];
  ask: { type: "column" | "original"; file?: string; text: string; options?: { column: string; samples: string[] }[] } | null;
  total: number | null; unmatched: number | null;
  missing: { original_rows: number; returned_rows: number; exact_duplicate_removed: number; missing_no_duplicate_found: number } | null;
  quality: { status: string; score_before: number | null; score_after: number | null } | null; partial: boolean | null;
  waiting: { text: string } | null; live: { rows: number; percent?: number; minutes?: number; dataset_id?: string; uploaded_id?: string } | null;
  adaption: { dataset_id?: string } | null; sent_back: { dataset_id: string; sha256: string } | null;
  examples: { n: number; prompt: string; answer: string; values: Record<string, string> }[] | null; expires_at: string | null;
};
export type Num = { value: string; label: string; href: string };
export type ConfigT = {
  agents: boolean; demo: boolean; demo_real?: boolean; live: { available: boolean; wait_minutes?: number; rows: number; left: number }; keep_hours: number;
  numbers: { headline: Num[]; hero?: { question: string; original: string; adapted: string; source: string } } | null;
  videos: { pitch: boolean; walkthrough: boolean };
};
export type EventT = { id: number; kind: string; text: string; row: number | null };

export class ApiError extends Error {
  constructor(message: string, public status: number) { super(message); }
}

export async function api<T>(path: string, init: { method?: string; json?: unknown; form?: FormData } = {}): Promise<T> {
  let r: Response;
  try {
    r = await fetch("/api" + path, {
      method: init.method ?? (init.json !== undefined || init.form ? "POST" : "GET"),
      headers: { "X-Unflip": "1", ...(init.json !== undefined ? { "Content-Type": "application/json" } : {}) },
      keepalive: init.json !== undefined, // a click still counts when the page is refreshed right after it
      body: init.form ?? (init.json !== undefined ? JSON.stringify(init.json) : undefined),
    });
  } catch {
    throw new ApiError("We could not reach Unflip. Check your connection and try again.", 0);
  }
  const body = await r.json().catch(() => null);
  if (!r.ok) throw new ApiError(typeof body?.error === "string" ? body.error : "Something went wrong. Try again.", r.status);
  return body as T;
}

/** Live updates through server-sent events, with polling when the stream cannot connect. */
export function follow(id: string, onUpdate: (u: { events: EventT[]; state: string; counts: Counts }) => void) {
  let last = 0, stopped = false, timer = 0, source: EventSource | null = null;
  const take = (u: { events: EventT[]; state: string; counts: Counts }) => {
    if (u.events.length) last = u.events[u.events.length - 1].id;
    onUpdate(u);
  };
  const poll = async () => {
    if (stopped) return;
    try { take(await api(`/runs/${id}/feed?after=${last}`)); } catch { /* try again below */ }
    timer = window.setTimeout(poll, 1500);
  };
  const connect = () => {
    source = new EventSource(`/api/runs/${id}/events?after=${last}`);
    source.onmessage = (e) => take(JSON.parse(e.data));
    source.addEventListener("end", () => source?.close());
    source.addEventListener("gone", () => source?.close());
    source.onerror = () => { source?.close(); if (!stopped) timer = window.setTimeout(poll, 500); };
  };
  connect();
  return () => { stopped = true; source?.close(); clearTimeout(timer); };
}
