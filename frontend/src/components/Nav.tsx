"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

const LINKS = [
  { href: "/", label: "Ask" },
  { href: "/evaluation", label: "Evaluation" },
  { href: "/corpus", label: "Corpus" },
  { href: "/architecture", label: "Architecture" },
] as const;

export function Nav() {
  const pathname = usePathname();
  return (
    <header className="sticky top-0 z-20 border-b border-line bg-canvas/85 backdrop-blur-md">
      <nav aria-label="Main" className="mx-auto flex h-14 max-w-6xl items-center justify-between gap-4 px-4 sm:px-6">
        <Link href="/" className="flex items-baseline gap-2 rounded-md">
          <span className="font-serif text-xl tracking-[-0.02em] text-ink-strong" translate="no">
            AskAgent
          </span>
          <span className="hidden text-xs text-muted sm:inline">FAST-NUCES Campus Assistant</span>
        </Link>
        <ul className="flex items-center gap-1 overflow-x-auto text-sm">
          {LINKS.map((l) => {
            const active = l.href === "/" ? pathname === "/" : pathname.startsWith(l.href);
            return (
              <li key={l.href}>
                <Link
                  href={l.href}
                  aria-current={active ? "page" : undefined}
                  className={`block rounded-md px-3 py-1.5 transition-colors duration-150 ${
                    active ? "bg-sunken text-ink-strong" : "text-muted hover:bg-sunken hover:text-ink-strong"
                  }`}
                >
                  {l.label}
                </Link>
              </li>
            );
          })}
        </ul>
      </nav>
    </header>
  );
}
