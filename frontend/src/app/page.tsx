import { Suspense } from "react";
import { AskView } from "@/components/ask/AskView";

export default function Home() {
  return (
    <Suspense fallback={<div className="mx-auto max-w-6xl px-4 pt-14 text-sm text-muted sm:px-6">Loading…</div>}>
      <AskView />
    </Suspense>
  );
}
