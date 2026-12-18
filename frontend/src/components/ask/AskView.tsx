"use client";

import { ArrowUp, Stop } from "@phosphor-icons/react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";
import { MODES, askStream, type Mode } from "@/lib/api";
import { AnswerCard, type Turn } from "./AnswerCard";
import { TraceTimeline } from "./TraceTimeline";

const EXAMPLES: { label: string; question: string }[] = [
  { label: "Attendance", question: "What is the minimum attendance needed to sit the final exam?" },
  { label: "Withdrawal deadline", question: "I'm in my third semester. Can I still withdraw from a course on 20 May 2027?" },
  { label: "CGPA", question: "My CGPA is 3.10 after 64 credit hours. This semester I got A, B, B+ and C+ in four 3-credit courses and A- in a 1-credit lab. What is my new CGPA?" },
  { label: "Fee refund", question: "Fall 2026 classes started on 17 August. If I leave on 3 September, how much tuition is refunded?" },
  { label: "Probation", question: "I'm a BS student with a CGPA of 1.85 after 40 credit hours. Am I on academic warning?" },
  { label: "Honours", question: "What CGPA do I need to graduate Magna Cum Laude?" },
];

function isMode(v: string | null): v is Mode {
  return v === "v1" || v === "v2" || v === "v3";
}

export function AskView() {
  const router = useRouter();
  const pathname = usePathname();
  const params = useSearchParams();
  const mode: Mode = isMode(params.get("mode")) ? (params.get("mode") as Mode) : "v2";

  const [question, setQuestion] = useState("");
  const [turns, setTurns] = useState<Turn[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const abortRef = useRef<AbortController | null>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);
  const running = turns.some((t) => t.status === "running");

  useEffect(() => () => abortRef.current?.abort(), []);

  const setMode = (m: Mode) => {
    const next = new URLSearchParams(params.toString());
    next.set("mode", m);
    router.replace(`${pathname}?${next.toString()}`, { scroll: false });
  };

  const update = useCallback((id: string, fn: (t: Turn) => Turn) => {
    setTurns((prev) => prev.map((t) => (t.id === id ? fn(t) : t)));
  }, []);

  const ask = async (q: string) => {
    const text = q.trim();
    if (text.length < 3 || running) return;
    const id = crypto.randomUUID().slice(0, 8);
    setTurns((prev) => [{ id, question: text, mode, status: "running", steps: [] }, ...prev]);
    setSelectedId(id);
    setQuestion("");
    const controller = new AbortController();
    abortRef.current = controller;
    try {
      await askStream(
        text,
        mode,
        (ev) => {
          if (ev.type === "step") update(id, (t) => ({ ...t, steps: [...t.steps, ev.event] }));
          else if (ev.type === "result") update(id, (t) => ({ ...t, status: "done", result: ev.result, steps: ev.result.trace }));
          else update(id, (t) => ({ ...t, status: "error", error: ev.message }));
        },
        controller.signal,
      );
      update(id, (t) => (t.status === "running" ? { ...t, status: "error", error: "The connection closed before an answer arrived. Try again." } : t));
    } catch (err) {
      const aborted = err instanceof DOMException && err.name === "AbortError";
      update(id, (t) => ({
        ...t,
        status: "error",
        error: aborted ? "Stopped." : `${err instanceof Error ? err.message : "Request failed."} Check that the backend is running on port 8000.`,
      }));
    } finally {
      abortRef.current = null;
    }
  };

  const selected = turns.find((t) => t.id === selectedId) ?? turns[0];

  return (
    <div className="mx-auto max-w-6xl px-4 pb-24 pt-10 sm:px-6 sm:pt-14">
      <section className="max-w-3xl">
        <p className="text-xs font-medium uppercase tracking-[0.12em] text-muted">FAST-NUCES · Academic Rules, Fees, Calendar, Programmes</p>
        <h1 className="mt-3 font-serif text-4xl leading-[1.08] tracking-[-0.03em] text-ink-strong sm:text-5xl">
          Ask the handbook, not the hallway.
        </h1>
        <p className="mt-4 max-w-2xl text-[15px] text-muted">
          Every answer is drawn from 40 public FAST-NUCES documents, cited line by line, and checked by a verifier agent before you see it. GPA and date questions go to calculators instead of guesswork.
        </p>
      </section>

      <form
        className="mt-8 max-w-3xl"
        onSubmit={(e) => {
          e.preventDefault();
          void ask(question);
        }}
      >
        <fieldset className="mb-3">
          <legend className="sr-only">System Version</legend>
          <div role="radiogroup" aria-label="System version" className="inline-flex flex-wrap gap-1 rounded-lg border border-line bg-surface p-1">
            {MODES.map((m) => (
              <button
                key={m.id}
                type="button"
                role="radio"
                aria-checked={mode === m.id}
                title={m.description}
                onClick={() => setMode(m.id)}
                className={`rounded-md px-3 py-1.5 text-sm transition-colors duration-150 ${mode === m.id ? "bg-ink-strong text-white" : "text-muted hover:bg-sunken hover:text-ink-strong"}`}
              >
                <span className="font-mono text-xs opacity-70">{m.short}</span> {m.label}
              </button>
            ))}
          </div>
          <p className="mt-1.5 text-xs text-muted">{MODES.find((m) => m.id === mode)?.description}</p>
        </fieldset>

        <div className="rounded-xl border border-line bg-surface transition-colors duration-150 focus-within:border-[#cfcdc8]">
          <label htmlFor="question" className="sr-only">
            Your Question
          </label>
          <textarea
            id="question"
            ref={inputRef}
            name="question"
            rows={3}
            maxLength={1000}
            autoComplete="off"
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
                e.preventDefault();
                void ask(question);
              }
            }}
            placeholder="Ask about attendance, withdrawal deadlines, fees, GPA…"
            className="block w-full resize-none rounded-xl bg-transparent px-4 pt-3 text-[15px] text-ink-strong placeholder:text-faint focus:outline-none"
          />
          <div className="flex items-center justify-between gap-3 px-3 pb-3">
            <span className="text-xs text-faint">
              <kbd className="rounded border border-line bg-sunken px-1 font-mono text-[10px]">Enter</kbd> to ask ·{" "}
              <kbd className="rounded border border-line bg-sunken px-1 font-mono text-[10px]">Shift</kbd>+
              <kbd className="rounded border border-line bg-sunken px-1 font-mono text-[10px]">Enter</kbd> for a new line
            </span>
            {running ? (
              <button
                type="button"
                onClick={() => abortRef.current?.abort()}
                className="inline-flex items-center gap-1.5 rounded-md border border-line px-3 py-1.5 text-sm text-ink-strong transition-colors duration-150 hover:bg-sunken active:scale-[0.98]"
              >
                <Stop size={14} weight="fill" aria-hidden="true" />
                Stop
              </button>
            ) : (
              <button
                type="submit"
                disabled={question.trim().length < 3}
                className="inline-flex items-center gap-1.5 rounded-md bg-ink-strong px-3 py-1.5 text-sm text-white transition-[background-color,transform] duration-150 hover:bg-[#333] active:scale-[0.98] disabled:cursor-not-allowed disabled:bg-[#c9c7c2]"
              >
                Ask AskAgent
                <ArrowUp size={14} weight="bold" aria-hidden="true" />
              </button>
            )}
          </div>
        </div>
      </form>

      {turns.length === 0 ? (
        <section className="mt-10 max-w-3xl" aria-labelledby="examples-heading">
          <h2 id="examples-heading" className="text-xs font-medium uppercase tracking-[0.06em] text-muted">
            Try a Question
          </h2>
          <ul className="mt-3 grid gap-2 sm:grid-cols-2">
            {EXAMPLES.map((ex, i) => (
              <li key={ex.label} className="rise" style={{ "--index": i } as React.CSSProperties}>
                <button
                  type="button"
                  onClick={() => {
                    setQuestion(ex.question);
                    inputRef.current?.focus();
                  }}
                  className="h-full w-full rounded-lg border border-line bg-surface p-4 text-left transition-[box-shadow,border-color] duration-200 hover:border-[#d9d7d2] hover:shadow-[0_2px_8px_rgba(0,0,0,0.04)]"
                >
                  <span className="text-[11px] font-medium uppercase tracking-[0.06em] text-muted">{ex.label}</span>
                  <span className="mt-1 block text-sm text-ink-strong">{ex.question}</span>
                </button>
              </li>
            ))}
          </ul>
        </section>
      ) : (
        <div className="mt-10 grid gap-8 lg:grid-cols-[minmax(0,1fr)_360px]">
          <div className="min-w-0 space-y-6">
            {turns.map((t) => (
              <AnswerCard key={t.id} turn={t} selected={t.id === selected?.id} onSelect={() => setSelectedId(t.id)} />
            ))}
          </div>
          <aside className="lg:sticky lg:top-20 lg:max-h-[calc(100dvh-6rem)] lg:self-start lg:overflow-y-auto lg:overscroll-contain" aria-label="Agent trace">
            <div className="rounded-xl border border-line bg-surface p-5">
              <h2 className="text-xs font-medium uppercase tracking-[0.06em] text-muted">Agent Trace</h2>
              {selected && <p className="mt-1 line-clamp-2 break-words text-sm text-ink-strong">{selected.question}</p>}
              <div className="mt-4">
                <TraceTimeline events={selected?.steps ?? []} running={selected?.status === "running"} />
              </div>
            </div>
          </aside>
        </div>
      )}
    </div>
  );
}
