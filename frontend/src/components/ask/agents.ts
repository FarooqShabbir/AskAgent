import type { TraceEvent } from "@/lib/api";

export const AGENT_STYLE: Record<TraceEvent["agent"], { label: string; className: string }> = {
  router: { label: "Router", className: "bg-blue-bg text-blue-fg" },
  retrieval: { label: "Retrieval", className: "bg-green-bg text-green-fg" },
  tool: { label: "Tool", className: "bg-yellow-bg text-yellow-fg" },
  react: { label: "ReAct", className: "bg-purple-bg text-purple-fg" },
  answer: { label: "Answer", className: "bg-sunken text-ink" },
  verifier: { label: "Verifier", className: "bg-red-bg text-red-fg" },
  finalize: { label: "Done", className: "bg-sunken text-muted" },
  decline: { label: "Declined", className: "bg-sunken text-muted" },
  llm: { label: "LLM", className: "bg-sunken text-ink" },
};

export const ROUTE_LABEL: Record<string, string> = {
  docs: "Documents",
  tool: "Tool",
  both: "Documents + tool",
  out_of_scope: "Out of scope",
};

/** Citation numbers ([n]) that appear in an answer. */
export function citedNumbers(answer: string): Set<number> {
  const out = new Set<number>();
  for (const m of answer.matchAll(/\[(\d+)\]/g)) out.add(Number(m[1]));
  return out;
}
