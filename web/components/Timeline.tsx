"use client";

import { useEffect, useRef, type ReactNode } from "react";
import type { RunEvent } from "@/lib/types";
import { CATEGORY, OUTCOME, ROLE, TOOL } from "@/lib/text";
import { Evidence, type LoadEvidence } from "./Evidence";
import { Icon, type IconName } from "./Icon";
import { Lamp } from "./Lamp";

const ICON: Record<string, IconName> = {
  Triage: "bell", "Fixed data set": "boxes", Supervisor: "team", "Telemetry analyst": "pulse", "Change analyst": "branch", "Data analyst": "data",
  Investigator: "search", Diagnostician: "search", Critic: "scale", "Fix planner": "wrench", "Runbook search": "book", "Second look": "eye", "Team called": "team",
  "Fix blocked": "shield", "Waiting for a human": "hand", "Human decision": "hand", "Fix applied": "wrench", "Recovery check": "shield", "Fix undone": "undo", "Fix kept": "check",
};

function Tokens({ event }: { event: Extract<RunEvent, { kind: "decision" }> }) {
  const { cost } = event.payload;
  if (cost.provider === "rules") return null;
  return (
    <p className="text-sm text-soft">
      {cost.model}, {cost.prompt_tokens + cost.completion_tokens} tokens, {(cost.latency_ms / 1000).toFixed(1)} s
      {cost.failures.length > 0 && `, ${cost.failures.length} failed ${cost.failures.length === 1 ? "try" : "tries"}: ${cost.failures.join("; ")}`}
    </p>
  );
}

function describe(event: RunEvent, load: LoadEvidence): { who: string; body: ReactNode; tone?: "good" | "bad" | "wait" } | null {
  switch (event.kind) {
    case "triage":
      return null;
    case "evidence": {
      const { id, agent, tool, note, summary } = event.payload;
      const values = Object.values(event.payload.arguments).filter((v) => tool !== "search_runbooks" && typeof v !== "object");
      return {
        who: ROLE[agent] ?? agent,
        body: (
          <>
            <p className="font-medium">{TOOL[tool] ?? tool}{values.length > 0 && `: ${values.join(", ")}`} <span className="text-soft">({id})</span></p>
            <p className="line-clamp-4 font-mono text-[0.8rem] leading-relaxed break-words">{summary}</p>
            {event.payload.suspicious && <p className="text-sm font-medium">Suspicious text here was masked before the agent read it.</p>}
            {note && !note.startsWith("next step") && <p className="text-sm text-soft">{note}</p>}
            <Evidence id={id} load={load} />
          </>
        ),
      };
    }
    case "decision": {
      const { role, answer } = event.payload;
      if (answer.action === "tool") return null;
      let text = "";
      if (role === "supervisor") text = answer.next === "diagnose" ? "There is enough evidence to name a cause." : `Ask the ${ROLE[String(answer.next)]?.toLowerCase()}. ${String(answer.question ?? "")}`;
      else if (role === "diagnostician") text = `${CATEGORY[String(answer.category)]}${answer.service ? ` in ${String(answer.service)}` : ""}. ${String(answer.cause)}`;
      else if (role === "critic") text = answer.accepted ? "The evidence supports this cause." : `Not convinced. ${String(answer.problem)}`;
      else if (role === "remediator") text = answer.operation ? "Chose a fix." : `No safe automatic fix. ${String(answer.reason)}`;
      else text = String(answer.note || "Finished looking.");
      return { who: ROLE[role] ?? role, body: <><p>{text}</p><Tokens event={event} /></> };
    }
    case "fix_blocked":
      return { who: "Fix blocked", tone: "wait", body: <p>{event.payload.title}. Not shown for approval: {event.payload.reason}.</p> };
    case "approval_requested":
      return { who: "Waiting for a human", tone: "wait", body: <p>{event.payload.title}</p> };
    case "approval_decided":
      return { who: "Human decision", tone: event.payload.decision === "approved" ? "good" : "bad", body: <p>{event.payload.decision === "approved" ? "Approved" : "Rejected"} by {event.payload.decided_by}</p> };
    case "executed":
      return { who: "Fix applied", body: <p>{event.payload.detail}</p> };
    case "verified":
      return { who: "Recovery check", tone: event.payload.healthy ? "good" : "bad", body: <p>{event.payload.healthy ? "Every health check passes again." : "The shop is still unhealthy."}</p> };
    case "undone":
      return { who: "Fix undone", tone: "wait", body: <p>{event.payload.detail}</p> };
    case "kept":
      return { who: "Fix kept", tone: "wait", body: <p>{event.payload.title}. It helped, but something else is still broken.</p> };
    case "doubted":
      return { who: "Measured check", tone: "wait", body: <p>This cause does not fit: {event.payload.reason}.</p> };
    case "team_called":
      return { who: "Team called", body: <p>{event.payload.reason.charAt(0).toUpperCase() + event.payload.reason.slice(1)}</p> };
    case "finished": {
      const outcome = OUTCOME[event.payload.outcome];
      return { who: outcome?.label ?? "Finished", tone: outcome?.tone, body: <p>{event.payload.summary}</p> };
    }
  }
}

export function Timeline({ events, load }: { events: RunEvent[]; load: LoadEvidence }) {
  const list = useRef<HTMLOListElement>(null);
  // Keeps the newest step in view. This scrolls only the list, never the page.
  useEffect(() => { list.current?.scrollTo({ top: list.current.scrollHeight }); }, [events.length]);
  const start = events[0] ? new Date(events[0].at).getTime() : 0;
  return (
    <ol ref={list} tabIndex={0} className="divide-y divide-line min-h-0 flex-1 overflow-y-auto" aria-label="What happened, step by step">
      {events.map((event) => {
        const entry = describe(event, load);
        if (!entry) return null;
        return (
          <li key={event.id} className="step-in grid gap-y-1 px-4 py-3 text-base leading-snug">
            <p className="flex items-center gap-2 font-semibold"><span className="grid size-6 shrink-0 place-items-center text-accent">{entry.tone ? <Lamp tone={entry.tone} /> : <Icon name={ICON[entry.who] ?? "check"} className="size-5" />}</span>{entry.who}<span className="ml-auto text-sm font-normal text-soft tabular-nums">{((new Date(event.at).getTime() - start) / 1000).toFixed(1)} s</span></p>
            <div className="min-w-0">{entry.body}</div>
          </li>
        );
      })}
    </ol>
  );
}
