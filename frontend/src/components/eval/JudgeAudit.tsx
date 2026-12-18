"use client";

import { useEffect, useState } from "react";
import { getJSON, postJSON } from "@/lib/api";

type AuditItem = {
  id: string;
  version: "v1" | "v2" | "v3";
  type: string;
  question: string;
  reference_answer: string;
  answer: string;
  judge: { correctness: number; faithfulness: number | null; rationale: string };
};
type Agreement = { n: number; exact?: number; within_1?: number; mae?: number };
type AuditResult = { correctness: Agreement; faithfulness: Agreement };
type Score = { correctness?: number; faithfulness?: number };

function ScorePicker({ name, value, onChange, label }: { name: string; value?: number; onChange: (v: number) => void; label: string }) {
  return (
    <fieldset>
      <legend className="text-[11px] font-medium uppercase tracking-[0.06em] text-muted">{label}</legend>
      <div className="mt-1 flex gap-1">
        {[1, 2, 3, 4, 5].map((n) => (
          <label key={n} className={`flex h-8 w-8 cursor-pointer items-center justify-center rounded-md border text-sm transition-colors duration-150 has-[:focus-visible]:outline has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-blue-fg ${value === n ? "border-ink-strong bg-ink-strong text-white" : "border-line text-ink hover:bg-sunken"}`}>
            <input type="radio" name={name} value={n} checked={value === n} onChange={() => onChange(n)} className="sr-only" />
            {n}
          </label>
        ))}
      </div>
    </fieldset>
  );
}

export function JudgeAudit() {
  const [items, setItems] = useState<AuditItem[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [scores, setScores] = useState<Record<string, Score>>({});
  const [reveal, setReveal] = useState(false);
  const [saving, setSaving] = useState(false);
  const [result, setResult] = useState<AuditResult | null>(null);

  useEffect(() => {
    const c = new AbortController();
    getJSON<{ items: AuditItem[] }>("/api/eval/judge-audit", c.signal)
      .then((d) => setItems(d.items))
      .catch((e: unknown) => {
        if (!(e instanceof DOMException && e.name === "AbortError")) setError(e instanceof Error ? e.message : "Could not load the audit set.");
      });
    return () => c.abort();
  }, []);

  if (error) return <p role="alert" className="rounded-lg bg-red-bg px-3 py-2 text-sm text-red-fg">{error}</p>;
  if (!items) return <p className="text-sm text-muted">Loading audit set…</p>;

  const key = (it: AuditItem) => `${it.id}:${it.version}`;
  const complete = items.every((it) => scores[key(it)]?.correctness && (it.judge.faithfulness === null || scores[key(it)]?.faithfulness));

  const submit = async () => {
    setSaving(true);
    try {
      const payload = items.map((it) => ({ id: it.id, version: it.version, correctness: scores[key(it)].correctness, faithfulness: scores[key(it)].faithfulness ?? null }));
      setResult(await postJSON<AuditResult>("/api/eval/judge-audit", { scores: payload }));
      setReveal(true);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Saving failed.");
    } finally {
      setSaving(false);
    }
  };

  return (
    <div>
      <ol className="space-y-3">
        {items.map((it, i) => {
          const s = scores[key(it)] ?? {};
          return (
            <li key={key(it)} className="rounded-xl border border-line bg-surface p-5">
              <p className="font-mono text-[11px] text-muted">
                {i + 1}/10 · {it.id} · {it.version.toUpperCase()} · {it.type}
              </p>
              <p className="mt-1 break-words text-sm text-ink-strong">{it.question}</p>
              <div className="mt-3 grid gap-3 md:grid-cols-2">
                <div className="rounded-lg bg-sunken p-3">
                  <p className="text-[11px] font-medium uppercase tracking-[0.06em] text-muted">Reference</p>
                  <p className="mt-1 break-words text-sm leading-6 text-ink">{it.reference_answer}</p>
                </div>
                <div className="rounded-lg border border-line p-3">
                  <p className="text-[11px] font-medium uppercase tracking-[0.06em] text-muted">System Answer</p>
                  <p className="mt-1 max-h-48 overflow-y-auto whitespace-pre-wrap break-words text-sm leading-6 text-ink">{it.answer}</p>
                </div>
              </div>
              <div className="mt-3 flex flex-wrap items-end gap-6">
                <ScorePicker name={`c-${key(it)}`} label="Your Correctness" value={s.correctness} onChange={(v) => setScores((p) => ({ ...p, [key(it)]: { ...p[key(it)], correctness: v } }))} />
                {it.judge.faithfulness !== null && (
                  <ScorePicker name={`f-${key(it)}`} label="Your Faithfulness" value={s.faithfulness} onChange={(v) => setScores((p) => ({ ...p, [key(it)]: { ...p[key(it)], faithfulness: v } }))} />
                )}
                {reveal && (
                  <p className="tabular text-xs text-muted">
                    Judge: correctness {it.judge.correctness}
                    {it.judge.faithfulness !== null ? `, faithfulness ${it.judge.faithfulness}` : ""}. {it.judge.rationale}
                  </p>
                )}
              </div>
            </li>
          );
        })}
      </ol>
      <div className="mt-4 flex flex-wrap items-center gap-4">
        <button
          type="button"
          onClick={() => void submit()}
          disabled={!complete || saving}
          className="rounded-md bg-ink-strong px-4 py-2 text-sm text-white transition-[background-color,transform] duration-150 hover:bg-[#333] active:scale-[0.98] disabled:cursor-not-allowed disabled:bg-[#c9c7c2]"
        >
          {saving ? "Saving…" : "Save Scores & Compare"}
        </button>
        {!complete && <span className="text-xs text-muted">Score all 10 answers to compare with the judge.</span>}
        {result && (
          <p className="tabular text-sm text-ink-strong" aria-live="polite">
            Correctness agreement: {Math.round((result.correctness.exact ?? 0) * 100)}% exact, {Math.round((result.correctness.within_1 ?? 0) * 100)}% within 1 point (MAE {result.correctness.mae}).
            {result.faithfulness.n > 0 && ` Faithfulness: ${Math.round((result.faithfulness.exact ?? 0) * 100)}% exact, ${Math.round((result.faithfulness.within_1 ?? 0) * 100)}% within 1.`}
          </p>
        )}
      </div>
    </div>
  );
}
