export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export type Mode = "v1" | "v2" | "v3";

export const MODES: { id: Mode; label: string; short: string; description: string }[] = [
  { id: "v2", label: "AskAgent", short: "V2", description: "Router, retrieval, tool and verifier agents" },
  { id: "v3", label: "AskAgent + ReAct", short: "V3", description: "Tool questions solved with a Thought → Action → Observation loop" },
  { id: "v1", label: "LLM only", short: "V1", description: "Baseline: no documents, no tools" },
];

export type Source = {
  n: number;
  chunk_id: string;
  doc_id: string;
  title: string;
  source: string;
  date: string;
  page: number | null;
  score: number;
  text: string;
};

export type ToolCall = {
  name: string;
  args: Record<string, unknown>;
  result: Record<string, unknown> | string;
  is_error: boolean;
};

export type TraceEvent = {
  agent: "router" | "retrieval" | "tool" | "react" | "answer" | "verifier" | "finalize" | "decline" | "llm";
  title: string;
  t: number;
  detail?: string;
  hits?: { chunk_id: string; doc_id: string; title: string; page: number | null; score: number }[];
  args?: Record<string, unknown>;
  result?: unknown;
  is_error?: boolean;
  thought?: string;
  observation?: string;
  supported?: boolean;
  unsupported?: string[];
  missing?: string;
  abstained?: boolean;
};

export type Usage = {
  calls: number;
  input_tokens: number;
  output_tokens: number;
  cost_usd: number;
  by_agent: Record<string, number>;
  models?: string[];
};

export type AskResult = {
  mode: Mode;
  question: string;
  answer: string;
  route: string | null;
  route_reason?: string | null;
  abstained: boolean | null;
  verified: boolean | null;
  retries: number;
  queries: string[];
  sources: Source[];
  tool_calls: ToolCall[];
  trace: TraceEvent[];
  usage: Usage;
  latency_s: number;
};

export type StreamEvent =
  | { type: "step"; node: string; event: TraceEvent }
  | { type: "result"; result: AskResult }
  | { type: "error"; status: number; message: string };

/** POST a question and receive agent steps as server-sent events. */
export async function askStream(
  question: string,
  mode: Mode,
  onEvent: (ev: StreamEvent) => void,
  signal?: AbortSignal,
): Promise<void> {
  const res = await fetch(`${API_URL}/api/ask/stream`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ question, mode }),
    signal,
  });
  if (!res.ok || !res.body) {
    let message = `The backend returned ${res.status}.`;
    try {
      const body = await res.json();
      if (body?.detail) message = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail);
    } catch {
      /* keep the status message */
    }
    throw new Error(message);
  }
  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    let idx: number;
    while ((idx = buffer.indexOf("\n\n")) >= 0) {
      const chunk = buffer.slice(0, idx);
      buffer = buffer.slice(idx + 2);
      const line = chunk.split("\n").find((l) => l.startsWith("data: "));
      if (line) onEvent(JSON.parse(line.slice(6)) as StreamEvent);
    }
  }
}

export async function getJSON<T>(path: string, signal?: AbortSignal): Promise<T> {
  const res = await fetch(`${API_URL}${path}`, { signal });
  if (!res.ok) {
    let message = `Request failed (${res.status}).`;
    try {
      const body = await res.json();
      if (body?.detail) message = body.detail;
    } catch {
      /* keep the status message */
    }
    throw new Error(message);
  }
  return res.json() as Promise<T>;
}

export async function postJSON<T>(path: string, body: unknown): Promise<T> {
  const res = await fetch(`${API_URL}${path}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!res.ok) throw new Error(`Request failed (${res.status}).`);
  return res.json() as Promise<T>;
}

export const numberFmt = new Intl.NumberFormat("en-US");
export const usdFmt = new Intl.NumberFormat("en-US", { style: "currency", currency: "USD", minimumFractionDigits: 3, maximumFractionDigits: 3 });
export const pctFmt = new Intl.NumberFormat("en-US", { style: "percent", maximumFractionDigits: 0 });
export const dateFmt = new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" });
