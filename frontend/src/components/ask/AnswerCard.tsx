"use client";

import { ArrowSquareOut, CheckCircle, Prohibit, WarningCircle } from "@phosphor-icons/react";
import { MODES, numberFmt, type AskResult, type Source, type TraceEvent } from "@/lib/api";
import { AnswerBody } from "./AnswerBody";
import { ROUTE_LABEL, citedNumbers } from "./agents";

export type Turn = {
  id: string;
  question: string;
  mode: AskResult["mode"];
  status: "running" | "done" | "error";
  steps: TraceEvent[];
  result?: AskResult;
  error?: string;
};

function Badge({ children, tone = "neutral" }: { children: React.ReactNode; tone?: "neutral" | "green" | "red" | "yellow" | "blue" }) {
  const tones = {
    neutral: "bg-sunken text-ink",
    green: "bg-green-bg text-green-fg",
    red: "bg-red-bg text-red-fg",
    yellow: "bg-yellow-bg text-yellow-fg",
    blue: "bg-blue-bg text-blue-fg",
  } as const;
  return <span className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-[11px] font-medium uppercase tracking-[0.05em] ${tones[tone]}`}>{children}</span>;
}

function SourceItem({ s, turnId, cited }: { s: Source; turnId: string; cited: boolean }) {
  return (
    <li id={`src-${turnId}-${s.n}`} className={`scroll-mt-24 rounded-lg border border-line p-3 target:border-blue-fg target:bg-blue-bg/40 ${cited ? "bg-surface" : "bg-canvas"}`}>
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="text-sm text-ink-strong">
            <span className="mr-1.5 font-mono text-xs text-blue-fg">[{s.n}]</span>
            {s.title}
            {s.page ? <span className="text-muted"> · p. {s.page}</span> : null}
          </p>
          <p className="mt-0.5 text-xs text-muted">
            <span className="tabular">{s.date}</span> · similarity <span className="tabular">{s.score.toFixed(2)}</span>
          </p>
        </div>
        <a
          href={s.source}
          target="_blank"
          rel="noopener noreferrer"
          aria-label={`Open the original document: ${s.title}`}
          className="shrink-0 rounded p-1 text-muted transition-colors duration-150 hover:bg-sunken hover:text-ink-strong"
        >
          <ArrowSquareOut size={16} weight="bold" aria-hidden="true" />
        </a>
      </div>
      <details className="group mt-2">
        <summary className="cursor-pointer list-none text-xs text-muted hover:text-ink-strong">
          <span className="line-clamp-2 break-words group-open:hidden">{s.text}</span>
          <span className="hidden group-open:inline">Hide excerpt</span>
        </summary>
        <p className="mt-1 whitespace-pre-wrap break-words text-xs leading-5 text-ink">{s.text}</p>
      </details>
    </li>
  );
}

export function AnswerCard({ turn, selected, onSelect }: { turn: Turn; selected: boolean; onSelect: () => void }) {
  const r = turn.result;
  const mode = MODES.find((m) => m.id === turn.mode);
  const cited = r ? citedNumbers(r.answer) : new Set<number>();
  const citedSources = r?.sources.filter((s) => cited.has(s.n)) ?? [];
  const otherSources = r?.sources.filter((s) => !cited.has(s.n)) ?? [];

  return (
    <article
      className={`rise rounded-xl border bg-surface p-5 transition-shadow duration-200 sm:p-7 ${selected ? "border-[#d9d7d2] shadow-[0_2px_8px_rgba(0,0,0,0.04)]" : "border-line"}`}
      aria-busy={turn.status === "running"}
    >
      <header className="flex flex-wrap items-start justify-between gap-3">
        <h2 className="min-w-0 break-words font-serif text-2xl leading-tight tracking-[-0.02em] text-ink-strong">{turn.question}</h2>
        <button
          type="button"
          onClick={onSelect}
          aria-pressed={selected}
          className={`shrink-0 rounded-md border px-2.5 py-1 text-xs transition-colors duration-150 ${selected ? "border-ink-strong bg-ink-strong text-white" : "border-line text-muted hover:text-ink-strong"}`}
        >
          {selected ? "Showing Trace" : "Show Trace"}
        </button>
      </header>

      <div className="mt-3 flex flex-wrap items-center gap-2">
        <Badge>{mode?.short} · {mode?.label}</Badge>
        {r?.route && <Badge tone="blue">{ROUTE_LABEL[r.route] ?? r.route}</Badge>}
        {r && r.mode !== "v1" && r.route !== "out_of_scope" && (r.abstained ? (
          <Badge tone="yellow"><Prohibit size={12} weight="bold" aria-hidden="true" />Not in documents</Badge>
        ) : r.verified ? (
          <Badge tone="green"><CheckCircle size={12} weight="bold" aria-hidden="true" />Verified</Badge>
        ) : (
          <Badge tone="red"><WarningCircle size={12} weight="bold" aria-hidden="true" />Unverified</Badge>
        ))}
        {r && r.retries > 0 && <Badge tone="yellow">{r.retries} {r.retries === 1 ? "retry" : "retries"}</Badge>}
      </div>

      <div className="mt-5">
        {turn.status === "running" && (
          <div className="space-y-2" aria-hidden="true">
            <div className="pulse-dot h-3 w-11/12 rounded bg-sunken" />
            <div className="pulse-dot h-3 w-4/5 rounded bg-sunken" />
            <div className="pulse-dot h-3 w-2/3 rounded bg-sunken" />
          </div>
        )}
        {turn.status === "error" && (
          <p role="alert" className="rounded-lg bg-red-bg px-3 py-2 text-sm text-red-fg">
            {turn.error}
          </p>
        )}
        {r && <AnswerBody text={r.answer} turnId={turn.id} />}
      </div>

      {r && r.tool_calls.length > 0 && (
        <section className="mt-6">
          <h3 className="text-xs font-medium uppercase tracking-[0.06em] text-muted">Tool Results</h3>
          <ul className="mt-2 space-y-2">
            {r.tool_calls.map((t, i) => (
              <li key={i} id={`tool-${turn.id}-T${i + 1}`} className="scroll-mt-24 rounded-lg border border-line bg-canvas p-3 target:border-yellow-fg">
                <p className="text-sm text-ink-strong">
                  <span className="mr-1.5 font-mono text-xs text-yellow-fg">[T{i + 1}]</span>
                  <span className="font-mono">{t.name}</span>
                  {t.is_error && <span className="ml-2 text-xs text-red-fg">error</span>}
                </p>
                <code className="mt-1 block whitespace-pre-wrap break-words font-mono text-[11px] leading-5 text-muted">
                  {JSON.stringify(Object.fromEntries(Object.entries(t.args).filter(([, v]) => v !== null)))}
                </code>
                <code className="mt-1 block whitespace-pre-wrap break-words font-mono text-[11px] leading-5 text-ink">
                  {typeof t.result === "string" ? t.result : JSON.stringify(t.result)}
                </code>
              </li>
            ))}
          </ul>
        </section>
      )}

      {r && r.sources.length > 0 && (
        <section className="mt-6">
          <h3 className="text-xs font-medium uppercase tracking-[0.06em] text-muted">
            {citedSources.length ? "Cited Sources" : "Retrieved Sources"}
          </h3>
          <ul className="mt-2 space-y-2">
            {(citedSources.length ? citedSources : otherSources).map((s) => (
              <SourceItem key={s.chunk_id} s={s} turnId={turn.id} cited={citedSources.length > 0} />
            ))}
          </ul>
          {citedSources.length > 0 && otherSources.length > 0 && (
            <details className="mt-2">
              <summary className="cursor-pointer text-xs text-muted hover:text-ink-strong">
                {otherSources.length} more retrieved, not cited
              </summary>
              <ul className="mt-2 space-y-2">
                {otherSources.map((s) => (
                  <SourceItem key={s.chunk_id} s={s} turnId={turn.id} cited={false} />
                ))}
              </ul>
            </details>
          )}
        </section>
      )}

      {r && (
        <footer className="tabular mt-6 border-t border-line pt-3 font-mono text-[11px] text-muted">
          {r.usage.calls} LLM {r.usage.calls === 1 ? "call" : "calls"} · {numberFmt.format(r.usage.input_tokens + r.usage.output_tokens)} tokens{r.usage.models?.length ? ` · ${r.usage.models.join(", ")}` : ""} · {r.latency_s.toFixed(1)}&nbsp;s
        </footer>
      )}
    </article>
  );
}
