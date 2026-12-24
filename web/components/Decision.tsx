"use client";

import { useState } from "react";
import type { Approval } from "@/lib/types";

export type Decide = (planHash: string, decision: "approved" | "rejected") => Promise<void>;

interface Props {
  approval: Approval;
  decided: string | null;
  onDecide?: Decide;
}

function Change({ approval }: { approval: Approval }) {
  const { type, service, old_text, new_text, ...rest } = approval.operation;
  if (old_text !== undefined) {
    return (
      <div className="overflow-auto rounded-xl border border-line bg-inset font-mono text-xs leading-relaxed">
        <pre className="border-l-4 border-bad p-2 whitespace-pre-wrap"><span className="sr-only">Removed: </span>- {old_text}</pre>
        <pre className="border-l-4 border-good p-2 whitespace-pre-wrap"><span className="sr-only">Added: </span>+ {new_text}</pre>
      </div>
    );
  }
  const values = Object.entries({ service, action: type.replaceAll("_", " "), ...rest });
  return (
    <dl className="grid grid-cols-[auto_1fr] gap-x-4 rounded-xl border border-line bg-inset px-3 py-2 text-sm">
      {values.map(([key, value]) => <div key={key} className="contents"><dt className="text-soft">{key}</dt><dd className="font-mono break-all">{String(value)}</dd></div>)}
    </dl>
  );
}

export function DecisionPanel({ approval, decided, onDecide }: Props) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  async function choose(decision: "approved" | "rejected") {
    if (!onDecide) return;
    setBusy(true);
    setError("");
    try {
      await onDecide(approval.plan_hash, decision);
    } catch (problem) {
      setError(problem instanceof Error ? problem.message : "The decision was not saved. Try again.");
    } finally {
      setBusy(false);
    }
  }
  return (
    <section className={`grid gap-3 ${decided ? "panel p-5" : "framed paper decision p-4"}`} aria-labelledby="fix">
      <h2 id="fix" className="font-sans text-2xl leading-tight font-bold wrap-anywhere">{approval.title}</h2>
      <p>{approval.reason}</p>
      {approval.suspicious && approval.suspicious.length > 0 && (
        <div className="rounded-xl border-2 border-wait px-3 py-2 text-sm">
          <p className="font-semibold">Warning: some of the evidence tried to give orders.</p>
          <p>Found in {approval.suspicious.map((s) => (s.id === "report" ? "the incident report" : `evidence ${s.id}`)).join(", ")}. The agent saw it masked. Read the original text and check that this fix makes sense before you approve.</p>
        </div>
      )}
      <Change approval={approval} />
      <p className="text-sm text-soft">Risk: {approval.risk}. Attempt {approval.attempt}.</p>
      {decided && <p className="font-semibold">{decided === "approved" ? "Approved" : "Rejected"}</p>}
      {!decided && onDecide && (
        <div className="flex flex-wrap gap-3">
          <button type="button" className="button button-main" disabled={busy} onClick={() => void choose("approved")}>Approve fix</button>
          <button type="button" className="button" disabled={busy} onClick={() => void choose("rejected")}>Reject fix</button>
        </div>
      )}
      {!decided && !onDecide && <p className="text-sm">Nothing changes until a human approves.</p>}
      {error && <p role="alert" className="text-bad">{error}</p>}
    </section>
  );
}
