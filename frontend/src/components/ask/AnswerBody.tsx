"use client";

import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";

/** Renders the answer markdown and turns [1] / [T1] citations into links to the source list. */
export function AnswerBody({ text, turnId }: { text: string; turnId: string }) {
  const linked = text.replace(/\[(T?\d+)\](?!\()/g, (_m, n: string) => `[${n}](#cite-${n})`);
  return (
    <div className="prose-answer text-[15px] leading-relaxed text-ink">
      <ReactMarkdown
        remarkPlugins={[remarkGfm]}
        components={{
          a({ href, children }) {
            if (href?.startsWith("#cite-")) {
              const id = href.slice(6);
              const isTool = id.startsWith("T");
              return (
                <a
                  href={`#${isTool ? "tool" : "src"}-${turnId}-${id}`}
                  aria-label={isTool ? `Tool result ${id}` : `Source ${id}`}
                  className={`mx-[1px] inline-flex min-w-[1.4rem] -translate-y-[1px] items-center justify-center rounded px-1 align-baseline font-mono text-[11px] leading-5 no-underline transition-colors duration-150 ${
                    isTool ? "bg-yellow-bg text-yellow-fg hover:bg-[#f5e7bd]" : "bg-blue-bg text-blue-fg hover:bg-[#cbe9fb]"
                  }`}
                >
                  {children}
                </a>
              );
            }
            return (
              <a href={href} target="_blank" rel="noopener noreferrer" className="underline decoration-line underline-offset-2 hover:decoration-ink">
                {children}
              </a>
            );
          },
        }}
      >
        {linked}
      </ReactMarkdown>
    </div>
  );
}
