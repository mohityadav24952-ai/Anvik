"use client";

import { useState } from "react";
import type { EvidenceDetail } from "@/lib/types";

export type LoadEvidence = (id: string) => Promise<EvidenceDetail>;

/** The full tool answer. It is loaded only when someone opens it. */
export function Evidence({ id, load }: { id: string; load: LoadEvidence }) {
  const [detail, setDetail] = useState<EvidenceDetail | null>(null);
  const [error, setError] = useState("");
  async function open(isOpen: boolean) {
    if (!isOpen || detail) return;
    setError("");
    try {
      setDetail(await load(id));
    } catch (problem) {
      setError(problem instanceof Error ? problem.message : "Could not load the evidence.");
    }
  }
  return (
    <details className="mt-1" onToggle={(event) => void open(event.currentTarget.open)}>
      <summary className="inline-block py-1 text-sm link">Full tool answer</summary>
      {error && <p role="alert" className="text-sm text-bad">{error}</p>}
      {!detail && !error && <p className="text-sm">Loading</p>}
      {detail && <pre tabIndex={0} className="mt-1 max-h-80 overflow-auto rounded-xl bg-inset p-3 font-mono text-xs leading-relaxed whitespace-pre-wrap break-words">{JSON.stringify(detail.data, null, 2)}</pre>}
    </details>
  );
}
