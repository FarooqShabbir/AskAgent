import type { Metadata } from "next";
import { EvalView } from "@/components/eval/EvalView";

export const metadata: Metadata = { title: "Evaluation · AskAgent" };

export default function EvaluationPage() {
  return (
    <div className="mx-auto max-w-6xl px-4 pb-24 pt-10 sm:px-6 sm:pt-14">
      <header className="max-w-3xl">
        <p className="text-xs font-medium uppercase tracking-[0.12em] text-muted">Part D · Evaluation</p>
        <h1 className="mt-3 font-serif text-4xl leading-[1.08] tracking-[-0.03em] text-ink-strong">Does Each Layer Earn Its Place?</h1>
        <p className="mt-4 text-[15px] text-muted">
          V1 is the language model alone. V2 adds retrieval, tools and a verifier. V3 adds the ReAct loop from Yao et al. Each version answers the same 30 questions and is scored by an LLM judge, with recall and tool results checked programmatically.
        </p>
      </header>
      <div className="mt-10">
        <EvalView />
      </div>
    </div>
  );
}
