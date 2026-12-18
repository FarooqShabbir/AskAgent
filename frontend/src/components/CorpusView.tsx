"use client";

import { ArrowSquareOut } from "@phosphor-icons/react";
import { useEffect, useState } from "react";
import { dateFmt, getJSON, numberFmt } from "@/lib/api";

type Doc = {
  doc_id: string;
  title: string;
  source: string;
  date: string;
  retrieved: string;
  category: string;
  kind: "html" | "pdf";
  pages: number | null;
  chars: number;
};
type CorpusResponse = {
  documents: Doc[];
  index: { documents: number; chunks: number; embed_model: string; chunk_tokens: number; chunk_overlap: number; dim: number };
};

const CATEGORY_TONE: Record<string, string> = {
  policy: "bg-blue-bg text-blue-fg",
  fees: "bg-yellow-bg text-yellow-fg",
  admissions: "bg-green-bg text-green-fg",
  calendar: "bg-red-bg text-red-fg",
  courses: "bg-purple-bg text-purple-fg",
  facilities: "bg-sunken text-ink",
};

export function CorpusView() {
  const [data, setData] = useState<CorpusResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [category, setCategory] = useState<string>("all");

  useEffect(() => {
    const c = new AbortController();
    getJSON<CorpusResponse>("/api/corpus", c.signal)
      .then(setData)
      .catch((e: unknown) => {
        if (!(e instanceof DOMException && e.name === "AbortError")) setError(e instanceof Error ? e.message : "Could not load the corpus.");
      });
    return () => c.abort();
  }, []);

  if (error) return <p role="alert" className="rounded-lg bg-red-bg px-3 py-2 text-sm text-red-fg">{error} Start the backend with <code className="font-mono">uvicorn app.main:app --port 8000</code>.</p>;
  if (!data) return <p className="text-sm text-muted">Loading corpus…</p>;

  const categories = ["all", ...Array.from(new Set(data.documents.map((d) => d.category))).sort()];
  const docs = data.documents.filter((d) => category === "all" || d.category === category);
  const stats = [
    { label: "Documents", value: numberFmt.format(data.index.documents) },
    { label: "Chunks", value: numberFmt.format(data.index.chunks) },
    { label: "Chunk Size", value: `${data.index.chunk_tokens} tokens, ${data.index.chunk_overlap} overlap` },
    { label: "Embeddings", value: `${data.index.embed_model.split("/").pop()} · ${data.index.dim}-d` },
  ];

  return (
    <>
      <dl className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        {stats.map((s, i) => (
          <div key={s.label} className="rise rounded-xl border border-line bg-surface p-5" style={{ "--index": i } as React.CSSProperties}>
            <dt className="text-[11px] font-medium uppercase tracking-[0.06em] text-muted">{s.label}</dt>
            <dd className="tabular mt-1 break-words text-lg text-ink-strong">{s.value}</dd>
          </div>
        ))}
      </dl>

      <div className="mt-8 flex flex-wrap gap-1" role="tablist" aria-label="Filter by category">
        {categories.map((c) => (
          <button
            key={c}
            type="button"
            role="tab"
            aria-selected={category === c}
            onClick={() => setCategory(c)}
            className={`rounded-md px-3 py-1.5 text-sm capitalize transition-colors duration-150 ${category === c ? "bg-ink-strong text-white" : "text-muted hover:bg-sunken hover:text-ink-strong"}`}
          >
            {c} <span className="tabular opacity-60">{c === "all" ? data.documents.length : data.documents.filter((d) => d.category === c).length}</span>
          </button>
        ))}
      </div>

      <div className="mt-4 overflow-x-auto rounded-xl border border-line bg-surface">
        <table className="w-full min-w-[640px] text-left text-sm">
          <thead className="border-b border-line text-[11px] uppercase tracking-[0.06em] text-muted">
            <tr>
              <th scope="col" className="px-4 py-3 font-medium">Title</th>
              <th scope="col" className="px-4 py-3 font-medium">Category</th>
              <th scope="col" className="px-4 py-3 font-medium">Format</th>
              <th scope="col" className="px-4 py-3 text-right font-medium">Size</th>
              <th scope="col" className="px-4 py-3 font-medium">Date</th>
            </tr>
          </thead>
          <tbody>
            {docs.map((d) => (
              <tr key={d.doc_id} className="border-b border-line last:border-0 hover:bg-canvas">
                <td className="px-4 py-3">
                  <a href={d.source} target="_blank" rel="noopener noreferrer" className="group inline-flex items-start gap-1.5 text-ink-strong">
                    <span className="break-words underline decoration-transparent underline-offset-2 transition-colors duration-150 group-hover:decoration-ink">{d.title}</span>
                    <ArrowSquareOut size={13} weight="bold" className="mt-1 shrink-0 text-faint" aria-hidden="true" />
                  </a>
                  <p className="font-mono text-[11px] text-faint" translate="no">{d.doc_id}</p>
                </td>
                <td className="px-4 py-3">
                  <span className={`rounded-full px-2 py-0.5 text-[10px] font-medium uppercase tracking-[0.06em] ${CATEGORY_TONE[d.category] ?? "bg-sunken text-ink"}`}>{d.category}</span>
                </td>
                <td className="px-4 py-3 font-mono text-xs uppercase text-muted">{d.kind}{d.pages ? ` · ${d.pages} pp` : ""}</td>
                <td className="tabular px-4 py-3 text-right text-xs text-muted">{numberFmt.format(d.chars)} chars</td>
                <td className="tabular px-4 py-3 text-xs text-muted">{dateFmt.format(new Date(d.date))}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="mt-3 text-xs text-muted">
        Date is the server&rsquo;s Last-Modified header when available, otherwise the retrieval date.
      </p>
    </>
  );
}
