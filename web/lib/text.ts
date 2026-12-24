export const CATEGORY: Record<string, string> = {
  bad_config: "Wrong setting",
  slow_query: "Slow database query",
  pool_exhaustion: "Database connections used up",
  code_bug: "Bug in the code",
  dependency_failure: "Outside service failed",
  api_contract: "API contract broken",
  schema_mismatch: "Database schema mismatch",
  resource_limit: "Memory limit reached",
  no_fault: "Nothing is broken",
  unknown: "Not sure",
};

export const OUTCOME: Record<string, { label: string; tone: "good" | "bad" | "wait" }> = {
  resolved: { label: "Recovered", tone: "good" },
  no_fault: { label: "Nothing was broken", tone: "good" },
  escalated: { label: "Handed to a human", tone: "wait" },
  rejected: { label: "Fix rejected", tone: "wait" },
  failed: { label: "Run stopped", tone: "bad" },
};

export const ROLE: Record<string, string> = {
  triage: "Triage",
  bundle: "Fixed data set",
  supervisor: "Supervisor",
  telemetry: "Telemetry analyst",
  change: "Change analyst",
  data: "Data analyst",
  investigator: "Investigator",
  diagnostician: "Diagnostician",
  critic: "Critic",
  remediator: "Fix planner",
  runbooks: "Runbook search",
  check: "Second look",
};

export const TOOL: Record<string, string> = {
  get_overview: "Checked overall health",
  get_metrics: "Compared metrics",
  search_logs: "Searched the logs",
  get_traces: "Followed requests",
  get_changes: "Listed recent changes",
  get_config: "Read the settings",
  get_release_diff: "Compared two releases",
  get_source: "Read the source code",
  get_contract: "Checked the API contract",
  get_database: "Checked the database schema",
  get_queries: "Checked the queries",
  search_runbooks: "Looked up the runbooks",
};

/** What each part of the shop does, in one sentence. */
export const SERVICE_JOB: Record<string, string> = {
  storefront: "Shows the pages that customers see.",
  orders: "Takes and saves each order.",
  pricing: "Calculates the price of each order.",
  inventory: "Knows what is in stock.",
  paygate: "Another company. It takes the payments.",
  "fx-rates": "Another company. It gives exchange rates.",
};

export const ENGINE = { rules: "Rules engine", llm: "Language model" } as const;
export const STRATEGY = { smart: "Quick look first, team when needed", multi: "Team of agents", single: "One agent", oneshot: "One question, fixed data" } as const;

export const percent = (value: number | null) => (value === null ? "None" : `${Math.round(value * 100)}%`);

export function ago(iso: string): string {
  const minutes = Math.max(0, Math.round((Date.now() - new Date(iso).getTime()) / 60_000));
  if (minutes < 1) return "just now";
  if (minutes < 60) return `${minutes} min ago`;
  if (minutes < 1440) return `${Math.round(minutes / 60)} h ago`;
  return `${Math.round(minutes / 1440)} days ago`;
}
