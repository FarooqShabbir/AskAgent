import type { Metadata } from "next";
import { CorpusView } from "@/components/CorpusView";

export const metadata: Metadata = { title: "Corpus · AskAgent" };

export default function CorpusPage() {
  return (
    <div className="mx-auto max-w-6xl px-4 pb-24 pt-10 sm:px-6 sm:pt-14">
      <header className="max-w-3xl">
        <p className="text-xs font-medium uppercase tracking-[0.12em] text-muted">Part A · RAG Pipeline</p>
        <h1 className="mt-3 font-serif text-4xl leading-[1.08] tracking-[-0.03em] text-ink-strong">The Corpus</h1>
        <p className="mt-4 text-[15px] text-muted">
          Public FAST-NUCES handbooks, prospectus sections, policy pages, fee schedules, the academic calendar and programme pages. Each document keeps its title, source and date; chunks are embedded with all-MiniLM-L6-v2 and stored in FAISS.
        </p>
      </header>
      <div className="mt-10">
        <CorpusView />
      </div>
    </div>
  );
}
