"use client";

import { useEffect, useMemo, useState } from "react";
import { getJSON } from "@/lib/api";
import { JudgeAudit } from "./JudgeAudit";

type VersionRow = {
  label: string;
  n: number;
  n_graded: number;
  correctness: number | null;
  correctness_answerable: number | null;
  faithfulness: number | null;
  recall_at_k: number | null;
  recall_any: number | null;
  tool_called_ok: number | null;
  tool_value_ok: number | null;
  refusal_ok: number | null;
  false_refusal: number | null;
  avg_latency_s: number | null;
  avg_cost_usd: number | null;
  avg_tokens: number | null;
  avg_llm_calls: number | null;
  retried: number | null;
  by_type: Record<string, { n: number; correctness: number | null; faithfulness: number | null }>;
};
type Detail = {
  id: string;
  version: "v1" | "v2" | "v3";
  type: string;
  question: string;
  answer: string;
  route: string | null;
  retries: number;
  latency_s: number;
  judge: { correctness: number; faithfulness: number | null; abstained: boolean; rationale: string } | null;
  recall_at_k: boolean | null;
  tool_value_ok: boolean | null;
  refusal_ok: boolean | null;
  tools_called: string[];
};
type Summary = {
  versions: Record<"v1" | "v2" | "v3", VersionRow>;
  retriever_only: Record<string, number>;
  model: string;
  judge_model: string;
  top_k: number;
  n_questions: number;
  types: Record<string, number>;
  paired?: { n: number; ids: string[] } & Partial<Record<"v1" | "v2" | "v3", { correctness: number | null; faithfulness: number | null }>>;
  details: Detail[];
};

/* Categorical slots 1-3 of the validated reference palette, fixed order V1, V2, V3. */
const SERIES = [
  { id: "v1", label: "V1 LLM alone", color: "#257de0" },
  { id: "v2", label: "V2 AskAgent", color: "#f47230" },
  { id: "v3", label: "V3 AskAgent + ReAct", color: "#00b894" },
] as const;

const fmtScore = (v: number | null) => (v === null ? "n/a" : v.toFixed(2));
const fmtPct = (v: number | null) => (v === null ? "n/a" : `${Math.round(v * 100)}%`);

function BarGroup({ title, scale, metrics, summary }: { title: string; scale: "score" | "pct"; metrics: { key: keyof VersionRow; label: string }[]; summary: Summary }) {
  const max = scale === "score" ? 5 : 1;
  const fmt = scale === "score" ? fmtScore : fmtPct;
  return (
    <figure className="rounded-xl border border-line bg-surface p-6">
      <figcaption className="text-[11px] font-medium uppercase tracking-[0.06em] text-muted">{title}</figcaption>
      <div className="mt-4 space-y-5">
        {metrics.map((m) => (
          <div key={m.key}>
            <p className="text-sm text-ink-strong">{m.label}</p>
            <ul className="mt-1.5 space-y-1">
              {SERIES.map((s) => {
                const v = summary.versions[s.id]?.[m.key] as number | null | undefined;
                const value = v ?? null;
                return (
                  <li key={s.id} className="group relative flex items-center gap-3">
                    <span className="w-8 shrink-0 font-mono text-[11px] text-muted">{s.id.toUpperCase()}</span>
                    <span className="relative h-3 flex-1 rounded-sm bg-sunken" tabIndex={0} aria-label={`${s.label}, ${m.label}: ${fmt(value)}`}>
                      {value !== null && (
                        <span className="absolute inset-y-0 left-0 rounded-r-[4px]" style={{ width: `${Math.max(0.5, (value / max) * 100)}%`, background: s.color }} />
                      )}
                      <span
                        role="tooltip"
                        className="pointer-events-none absolute -top-8 left-0 z-10 hidden whitespace-nowrap rounded-md border border-line bg-surface px-2 py-1 text-xs text-ink-strong shadow-[0_2px_8px_rgba(0,0,0,0.06)] group-hover:block group-focus-within:block"
                      >
                        {s.label} · {fmt(value)}
                      </span>
                    </span>
                    <span className="tabular w-12 shrink-0 text-right text-xs text-ink">{fmt(value)}</span>
                  </li>
                );
              })}
            </ul>
          </div>
        ))}
      </div>
    </figure>
  );
}

export function EvalView() {
  const [data, setData] = useState<Summary | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [version, setVersion] = useState<"all" | "v1" | "v2" | "v3">("all");
  const [qtype, setQtype] = useState<string>("all");

  useEffect(() => {
    const c = new AbortController();
    getJSON<Summary>("/api/eval", c.signal)
      .then(setData)
      .catch((e: unknown) => {
        if (!(e instanceof DOMException && e.name === "AbortError")) setError(e instanceof Error ? e.message : "Could not load results.");
      });
    return () => c.abort();
  }, []);

  const details = useMemo(
    () => (data?.details ?? []).filter((d) => (version === "all" || d.version === version) && (qtype === "all" || d.type === qtype)),
    [data, version, qtype],
  );

  if (error) return <p role="alert" className="rounded-lg bg-red-bg px-3 py-2 text-sm text-red-fg">{error}</p>;
  if (!data) return <p className="text-sm text-muted">Loading results…</p>;

  const rows: { key: keyof VersionRow; label: string; fmt: (v: number | null) => string }[] = [
    { key: "n", label: "Questions run", fmt: (v) => (v === null ? "n/a" : String(v)) },
    { key: "n_graded", label: "Questions judged", fmt: (v) => (v === null ? "n/a" : String(v)) },
    { key: "correctness", label: "Correctness (1–5)", fmt: fmtScore },
    { key: "faithfulness", label: "Faithfulness (1–5)", fmt: fmtScore },
    { key: "recall_at_k", label: `Recall@${data.top_k}, first search`, fmt: fmtPct },
    { key: "recall_any", label: "Recall, all searches", fmt: fmtPct },
    { key: "tool_called_ok", label: "Right tool called", fmt: fmtPct },
    { key: "tool_value_ok", label: "Tool result in answer", fmt: fmtPct },
    { key: "refusal_ok", label: "Correct “I don’t know”", fmt: fmtPct },
    { key: "false_refusal", label: "False refusals", fmt: fmtPct },
    { key: "retried", label: "Verifier retries used", fmt: fmtPct },
    { key: "avg_llm_calls", label: "LLM calls / question", fmt: (v) => (v === null ? "n/a" : v.toFixed(1)) },
    { key: "avg_latency_s", label: "Latency / question", fmt: (v) => (v === null ? "n/a" : `${v.toFixed(1)} s`) },
    { key: "avg_tokens", label: "Tokens / question", fmt: (v) => (v === null ? "n/a" : Math.round(v).toLocaleString("en-US")) },
  ];

  return (
    <>
      <p className="text-sm text-muted">
        {data.n_questions} questions ({data.types.docs} documents, {data.types.tool} tool, {data.types.both} documents + tool, {data.types.unanswerable} unanswerable) · system model <code className="font-mono">{data.model}</code> · judge <code className="font-mono">{data.judge_model}</code>
      </p>

      <div className="mt-6 overflow-x-auto rounded-xl border border-line bg-surface">
        <table className="w-full min-w-[560px] text-left text-sm">
          <caption className="sr-only">Evaluation results by system version</caption>
          <thead className="border-b border-line text-[11px] uppercase tracking-[0.06em] text-muted">
            <tr>
              <th scope="col" className="px-4 py-3 font-medium">Metric</th>
              {SERIES.map((s) => (
                <th key={s.id} scope="col" className="px-4 py-3 text-right font-medium">
                  <span className="inline-flex items-center gap-1.5">
                    <span className="h-2 w-2 rounded-sm" style={{ background: s.color }} aria-hidden="true" />
                    {s.label}
                  </span>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.key} className="border-b border-line last:border-0">
                <th scope="row" className="px-4 py-2.5 font-normal text-ink">{r.label}</th>
                {SERIES.map((s) => (
                  <td key={s.id} className="tabular px-4 py-2.5 text-right text-ink-strong">
                    {r.fmt((data.versions[s.id]?.[r.key] as number | null) ?? null)}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <div className="mt-6 grid gap-4 lg:grid-cols-[2fr_3fr]">
        <BarGroup title="LLM-Judge Score (1–5)" scale="score" summary={data} metrics={[{ key: "correctness", label: "Correctness" }, { key: "faithfulness", label: "Faithfulness" }]} />
        <BarGroup
          title="Rates"
          scale="pct"
          summary={data}
          metrics={[
            { key: "recall_at_k", label: `Recall@${data.top_k}` },
            { key: "tool_value_ok", label: "Tool result correct" },
            { key: "refusal_ok", label: "Correct refusal on unanswerable" },
          ]}
        />
      </div>
      <p className="mt-2 text-xs text-muted">
        {data.paired && data.paired.n > 0 && (
          <>
            Like-for-like on the {data.paired.n} questions judged for all three versions: correctness V1 {fmtScore(data.paired.v1?.correctness ?? null)}, V2 {fmtScore(data.paired.v2?.correctness ?? null)}, V3 {fmtScore(data.paired.v3?.correctness ?? null)}.{" "}
          </>
        )}
        n/a: V1 has no retrieval or tools, so recall and faithfulness do not apply. Retriever alone (raw question, no rewriting): recall@1 {fmtPct(data.retriever_only["recall@1"])}, recall@3 {fmtPct(data.retriever_only["recall@3"])}, recall@5 {fmtPct(data.retriever_only["recall@5"])}.
      </p>

      <section className="mt-16" aria-labelledby="by-question">
        <h2 id="by-question" className="font-serif text-2xl tracking-[-0.02em] text-ink-strong">Every Answer</h2>
        <div className="mt-4 flex flex-wrap gap-4">
          <div role="tablist" aria-label="Filter by version" className="flex flex-wrap gap-1">
            {(["all", "v1", "v2", "v3"] as const).map((v) => (
              <button key={v} type="button" role="tab" aria-selected={version === v} onClick={() => setVersion(v)} className={`rounded-md px-3 py-1.5 text-sm uppercase transition-colors duration-150 ${version === v ? "bg-ink-strong text-white" : "text-muted hover:bg-sunken hover:text-ink-strong"}`}>
                {v}
              </button>
            ))}
          </div>
          <div role="tablist" aria-label="Filter by question type" className="flex flex-wrap gap-1">
            {["all", "docs", "tool", "both", "unanswerable"].map((t) => (
              <button key={t} type="button" role="tab" aria-selected={qtype === t} onClick={() => setQtype(t)} className={`rounded-md px-3 py-1.5 text-sm capitalize transition-colors duration-150 ${qtype === t ? "bg-ink-strong text-white" : "text-muted hover:bg-sunken hover:text-ink-strong"}`}>
                {t}
              </button>
            ))}
          </div>
        </div>
        <ul className="mt-4 divide-y divide-line rounded-xl border border-line bg-surface">
          {details.map((d) => (
            <li key={`${d.version}-${d.id}`}>
              <details className="group px-4 py-3">
                <summary className="flex cursor-pointer list-none items-start gap-3">
                  <span className="mt-0.5 w-16 shrink-0 font-mono text-[11px] text-muted">{d.id} · {d.version.toUpperCase()}</span>
                  <span className="min-w-0 flex-1 break-words text-sm text-ink-strong">{d.question}</span>
                  <span className="tabular shrink-0 font-mono text-[11px] text-muted">
                    {d.judge ? `C ${d.judge.correctness} · F ${d.judge.faithfulness ?? "n/a"}` : "not judged"}
                  </span>
                </summary>
                <div className="mt-3 space-y-2 pl-0 sm:pl-[76px]">
                  <p className="whitespace-pre-wrap break-words text-sm leading-6 text-ink">{d.answer}</p>
                  <p className="text-xs text-muted">
                    {d.judge ? `Judge: ${d.judge.rationale}` : "Not judged (API unavailable when grading)"}
                    {d.route ? ` · route ${d.route}` : ""}
                    {d.retries ? ` · ${d.retries} retries` : ""}
                    {d.tools_called.length ? ` · tools ${d.tools_called.join(", ")}` : ""}
                    {d.recall_at_k !== null ? ` · gold source retrieved: ${d.recall_at_k ? "yes" : "no"}` : ""}
                    {d.tool_value_ok !== null ? ` · tool value correct: ${d.tool_value_ok ? "yes" : "no"}` : ""}
                  </p>
                </div>
              </details>
            </li>
          ))}
        </ul>
      </section>

      <section className="mt-16" aria-labelledby="audit">
        <h2 id="audit" className="font-serif text-2xl tracking-[-0.02em] text-ink-strong">Check the Judge</h2>
        <p className="mt-2 max-w-3xl text-sm text-muted">
          Score these 10 answers yourself, without looking at the judge&rsquo;s numbers first. Agreement between your scores and the judge&rsquo;s goes into the report.
        </p>
        <div className="mt-4">
          <JudgeAudit />
        </div>
      </section>
    </>
  );
}
