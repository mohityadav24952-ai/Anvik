import type { Approval, Diagnosis, Health, MetricWindow, Result, RunEvent, Service } from "./types";

export type Stage = "waiting" | "investigating" | "approval" | "fixing" | "finished";

export interface Marker {
  /** Number of minutes that had passed when this happened. */
  after: number;
  label: string;
  kind: "fix" | "undo";
}

export interface View {
  stage: Stage;
  alert: string;
  windows: MetricWindow[];
  slo: Health["slo"] | null;
  topology: Record<Service, string[]> | null;
  markers: Marker[];
  diagnosis: Diagnosis | null;
  approval: Approval | null;
  decided: string | null;
  focus: Service | null;
  /** How many pieces of evidence the agent read about each service. */
  clues: Partial<Record<Service, number>>;
  /** Why that service is in focus. */
  focusLabel: "checking" | "cause";
  recovery: { before: Health; after: Health; healthy: boolean } | null;
  result: (Result & { outcome: string }) | null;
}

/** Builds the whole screen from the events so far. Live runs and replays use this same function. */
export function buildView(events: RunEvent[]): View {
  const view: View = {
    stage: "waiting", alert: "", windows: [], slo: null, topology: null, markers: [], diagnosis: null,
    approval: null, decided: null, focus: null, clues: {}, focusLabel: "checking", recovery: null, result: null,
  };
  for (const event of events) {
    switch (event.kind) {
      case "triage":
        view.stage = "investigating";
        view.alert = event.payload.alert;
        view.windows = event.payload.metrics;
        view.slo = event.payload.health.slo;
        view.topology = event.payload.topology;
        break;
      case "evidence": {
        const service = event.payload.arguments.service;
        view.focus = typeof service === "string" ? (service as Service) : null;
        if (view.focus) view.clues[view.focus] = (view.clues[view.focus] ?? 0) + 1;
        view.focusLabel = "checking";
        break;
      }
      case "decision":
        if (event.payload.role === "diagnostician") {
          view.diagnosis = event.payload.answer as unknown as Diagnosis;
          view.focus = view.diagnosis.service;
          view.focusLabel = "cause";
        }
        break;
      case "approval_requested":
        view.stage = "approval";
        view.approval = event.payload;
        view.decided = null;
        view.focus = event.payload.operation.service;
        view.focusLabel = "cause";
        view.recovery = null;
        break;
      case "approval_decided":
        view.stage = "fixing";
        view.decided = event.payload.decision;
        break;
      case "executed":
        view.markers.push({ after: view.windows.length, label: event.payload.title, kind: "fix" });
        break;
      case "verified":
        view.windows = event.payload.metrics;
        view.recovery = event.payload;
        if (event.payload.healthy) view.focus = null;
        break;
      case "undone":
        view.stage = "investigating";
        view.markers.push({ after: view.windows.length, label: `Undone: ${event.payload.title}`, kind: "undo" });
        view.approval = null;
        view.diagnosis = null;
        view.focus = null;
        break;
      case "kept":
        view.stage = "investigating";
        view.approval = null;
        view.diagnosis = null;
        view.focus = null;
        break;
      case "finished":
        view.stage = "finished";
        view.focus = null;
        view.result = event.payload;
        break;
    }
  }
  return view;
}

/** One sentence that says what the agent does at this moment. */
export function now(events: RunEvent[], view: View): string {
  const last = events.at(-1);
  if (!last || view.stage === "waiting") return "Waiting for ANVIK to start";
  if (view.stage === "approval") return "Cause found. Your decision is needed";
  switch (last.kind) {
    case "triage": return "The shop is broken. ANVIK starts looking";
    case "evidence": {
      const where = view.focus ? ` of ${view.focus}` : "";
      return (READING[last.payload.tool] ?? "Reading the evidence{of}").replace("{of}", where);
    }
    case "decision":
      if (last.payload.role === "diagnostician" && view.diagnosis) return view.diagnosis.service ? `The cause seems to be in ${view.diagnosis.service}` : "ANVIK has an answer";
      if (last.payload.role === "critic") return last.payload.answer.accepted ? "A second agent agrees with the cause" : "A second agent doubts the cause";
      if (last.payload.role === "remediator") return "Choosing the safest fix";
      return "Deciding what to look at next";
    case "doubted": return "The measurements do not fit this cause. Looking again";
    case "team_called": return "This case is hard. Calling the team";
    case "approval_decided": return last.payload.decision === "approved" ? "Approved. Applying the fix once" : "Rejected. Nothing was changed";
    case "executed": return "Fix applied. Testing it with new traffic";
    case "verified": return last.payload.healthy ? "The shop works again" : "The shop still has a problem";
    case "undone": return "That fix did not help, so it was undone";
    case "kept": return "One problem solved. Looking for the other";
    case "fix_blocked": return "The evidence does not support this fix";
    case "finished": return NOW_FINISHED[last.payload.outcome] ?? "The run has ended";
    default: return "Working on the case";
  }
}

const READING: Record<string, string> = {
  get_overview: "Checking the health of every service", get_metrics: "Comparing the numbers{of}", search_logs: "Reading the logs{of}",
  get_traces: "Following single requests", get_changes: "Looking at recent changes{of}", get_config: "Reading the settings{of}",
  get_release_diff: "Comparing two releases{of}", get_source: "Reading the code{of}", get_contract: "Checking the API contract{of}",
  get_database: "Checking the database", get_queries: "Looking for slow queries{of}", search_runbooks: "Looking up known problems",
};
const NOW_FINISHED: Record<string, string> = {
  resolved: "Fixed and proven. The shop works again", no_fault: "Nothing was broken, so nothing was changed", escalated: "ANVIK could not solve this one",
  rejected: "Fix rejected. Nothing was changed", failed: "The run stopped early",
};

export function isHealthy(window: MetricWindow, slo: Health["slo"]): boolean {
  const restarts = Object.values(window.services).some((s) => s.restarts > 0);
  return window.error_rate <= slo.max_error_rate && window.p95_ms <= slo.max_p95_ms && window.probe_failures === 0 && !restarts;
}
