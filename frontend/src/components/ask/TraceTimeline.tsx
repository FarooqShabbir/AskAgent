"use client";

import type { TraceEvent } from "@/lib/api";
import { AGENT_STYLE } from "./agents";

function Json({ value }: { value: unknown }) {
  const text = typeof value === "string" ? value : JSON.stringify(value, null, 0);
  return (
    <code className="mt-1 block whitespace-pre-wrap break-words rounded bg-sunken px-2 py-1 font-mono text-[11px] leading-5 text-ink">
      {text}
    </code>
  );
}

function stripNulls(args: Record<string, unknown> | undefined) {
  if (!args) return {};
  return Object.fromEntries(Object.entries(args).filter(([, v]) => v !== null && v !== undefined));
}

export function TraceTimeline({ events, running }: { events: TraceEvent[]; running: boolean }) {
  if (!events.length && !running) {
    return <p className="text-sm text-muted">Agent steps for the selected question appear here.</p>;
  }
  return (
    <ol className="relative space-y-4 border-l border-line pl-5" aria-live="polite">
      {events.map((e, i) => {
        const style = AGENT_STYLE[e.agent] ?? AGENT_STYLE.llm;
        return (
          <li key={`${e.t}-${i}`} className="rise relative" style={{ "--index": 0 } as React.CSSProperties}>
            <span className="absolute -left-[25px] top-1.5 h-2 w-2 rounded-full border border-line bg-surface" aria-hidden="true" />
            <div className="flex flex-wrap items-center gap-2">
              <span className={`rounded-full px-2 py-0.5 text-[10px] font-medium uppercase tracking-[0.06em] ${style.className}`}>{style.label}</span>
              <span className="min-w-0 break-words text-sm text-ink-strong">{e.title}</span>
            </div>
            {e.detail && <p className="mt-1 text-xs leading-5 text-muted">{e.detail}</p>}
            {e.thought && <p className="mt-1 text-xs leading-5 text-muted"><span className="font-medium text-ink">Thought:</span> {e.thought}</p>}
            {e.hits && e.hits.length > 0 && (
              <ul className="mt-1.5 space-y-0.5">
                {e.hits.map((h) => (
                  <li key={h.chunk_id} className="flex items-baseline justify-between gap-3 text-xs">
                    <span className="min-w-0 truncate text-ink">
                      {h.title}
                      {h.page ? <span className="text-muted"> · p. {h.page}</span> : null}
                    </span>
                    <span className="tabular shrink-0 font-mono text-[11px] text-muted">{h.score.toFixed(2)}</span>
                  </li>
                ))}
              </ul>
            )}
            {e.args && <Json value={stripNulls(e.args)} />}
            {e.result !== undefined && <Json value={e.result} />}
            {e.observation && <Json value={e.observation} />}
            {e.agent === "verifier" && e.supported === false && (e.unsupported?.length || e.missing) ? (
              <div className="mt-1 space-y-0.5 text-xs leading-5 text-red-fg">
                {e.unsupported?.map((u) => <p key={u}>Unsupported: {u}</p>)}
                {e.missing && <p>Missing: {e.missing}</p>}
              </div>
            ) : null}
          </li>
        );
      })}
      {running && (
        <li className="relative">
          <span className="pulse-dot absolute -left-[25px] top-1.5 h-2 w-2 rounded-full bg-ink" aria-hidden="true" />
          <span className="text-sm text-muted">Working…</span>
        </li>
      )}
    </ol>
  );
}
