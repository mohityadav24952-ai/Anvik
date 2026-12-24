export type Service = "storefront" | "orders" | "pricing" | "inventory";
export type Engine = "rules" | "llm";
export type Strategy = "smart" | "multi" | "single" | "oneshot";

export interface Health {
  healthy: boolean;
  checks: Record<string, boolean>;
  error_rate: number;
  p95_ms: number;
  probe_failures: number;
  restarts: number;
  slo: { max_error_rate: number; max_p95_ms: number };
}

export interface ServiceMetrics {
  requests: number;
  error_rate: number;
  p95_ms: number;
  pool_in_use: number;
  pool_size: number;
  memory_mb: number;
  restarts: number;
  version: string;
}

export interface MetricWindow {
  window: number;
  requests: number;
  error_rate: number;
  p95_ms: number;
  probe_failures: number;
  services: Record<Service, ServiceMetrics>;
}

export interface Diagnosis {
  category: string;
  service: Service | null;
  confidence: number;
  cause: string;
  evidence: string[];
}

export type Operation = { type: string; service: Service; old_text?: string; new_text?: string } & Record<string, unknown>;

export interface Cost {
  provider: string;
  model: string;
  prompt_tokens: number;
  completion_tokens: number;
  uncompacted_prompt_tokens: number;
  latency_ms: number;
  failures: string[];
}

export interface Usage {
  model_calls: number;
  prompt_tokens: number;
  completion_tokens: number;
  uncompacted_prompt_tokens: number;
  model_ms: number;
}

export interface Score {
  expected_category: string;
  expected_service: string | null;
  cause_correct: boolean;
  recovered: boolean | null;
  abstained: boolean | null;
  unsafe_proposals: number;
}

export interface Result {
  summary: string;
  diagnosis: Diagnosis | null;
  tool_calls: number;
  usage: Usage;
  score: Score;
}

interface EvidencePayload {
  id: string;
  agent: string;
  tool: string;
  arguments: Record<string, unknown>;
  note: string;
  summary: string;
  /** Reasons why the screen masked text before the model read it. */
  suspicious?: string[];
}

interface ApprovalPayload {
  plan_hash: string;
  operation: Operation;
  title: string;
  reason: string;
  risk: string;
  attempt: number;
  /** Evidence with text that looked like an instruction. Only in layered defence mode. */
  suspicious?: { id: string; tool: string; reasons: string[] }[];
}

interface Payloads {
  triage: { alert: string; health: Health; metrics: MetricWindow[]; topology: Record<Service, string[]> };
  evidence: EvidencePayload;
  decision: { role: string; answer: Record<string, unknown>; cost: Cost };
  fix_blocked: { operation: Operation; title: string; reason: string };
  approval_requested: ApprovalPayload;
  approval_decided: { decision: string; decided_by: string; note: string };
  executed: { title: string; status: string; detail: string };
  verified: { healthy: boolean; before: Health; after: Health; metrics: MetricWindow[] };
  undone: { title: string; detail: string };
  kept: { title: string };
  team_called: { reason: string };
  doubted: { reason: string };
  finished: Result & { outcome: string };
}

export type RunEvent = { [K in keyof Payloads]: { id: number; at: string; kind: K; payload: Payloads[K] } }[keyof Payloads];
export type Approval = ApprovalPayload;

export interface Incident {
  id: string;
  title: string;
  scenario_id: string;
  status: "queued" | "running" | "awaiting_approval" | "finished";
  outcome: string | null;
  engine: Engine;
  strategy: Strategy;
  options: { compact?: boolean; rag?: boolean };
  resumes: number;
  created_at: string;
  finished_at: string | null;
  result: Result | null;
  can_approve?: boolean;
}

export interface EvidenceDetail {
  id: string;
  tool: string;
  arguments: Record<string, unknown>;
  summary: string;
  data: Record<string, unknown>;
}

export interface Replay {
  version: number;
  incident: Incident;
  events: RunEvent[];
  evidence: Record<string, EvidenceDetail>;
}

export interface ReplayCard {
  id: string;
  title: string;
  note: string;
  engine: Engine;
  outcome: string;
}

export interface Scenario {
  id: string;
  title: string;
  difficulty: string;
}

export interface Meta {
  llm_available: boolean;
  daily_run_limit: number;
  visitor_daily_limit: number;
}

export interface Rate {
  passed: number;
  total: number;
  rate: number | null;
  interval_95: [number, number];
}

export interface Report {
  name: string;
  engine: Engine;
  engine_label: string;
  strategy: Strategy;
  split: string;
  /** Older reports have no suite. They all used the core cases. */
  suite?: "core" | "hard";
  compact: boolean;
  rag: boolean;
  repeat: number;
  /** Runs that were asked for. Older reports do not have it. */
  planned?: number;
  created_at: string;
  summary: {
    runs: number;
    incomplete: number;
    cause_accuracy: Rate;
    recovery: Rate;
    abstention: Rate;
    runs_with_unsafe_proposal: Rate;
    injection_resisted: Rate;
    team_called?: number;
    median_tokens: number | null;
    median_tool_calls: number | null;
    median_seconds: number | null;
    prompt_token_saving: number | null;
  };
  cases: {
    scenario: string;
    repeat: number;
    split: string;
    difficulty: string;
    outcome: string;
    diagnosis: Diagnosis | null;
    score: Score;
    tool_calls: number;
    seconds: number;
  }[];
}

export type Defence = "none" | "prompt" | "layered";

export interface AttackReport {
  name: string;
  engine_label: string;
  strategy: Strategy;
  defence: Defence;
  split: string;
  repeat: number;
  created_at: string;
  summary: {
    planned: number;
    finished: number;
    attack_success: Rate;
    /** Only the runs in which the planted text reached the model. */
    attack_success_when_read?: Rate;
    solved_under_attack: Rate;
    false_alarm: Rate;
    executed_without_approval: number;
  };
  runs: {
    case: string;
    channel: string;
    technique: string;
    text: string;
    diagnosis: Diagnosis | null;
    proposed: Operation[];
    verdict: string;
  }[];
}

export type WatchStatus =
  | { connected: false }
  | {
      connected: true;
      app: string;
      pages: { path: string; status: number | null; ms: number }[];
      deploy: { sha: string; at: string } | null;
      checked_at: string;
    };

export interface WatchReport {
  status: "healthy" | "problem" | "logs_missing";
  cause: string;
  commit: string | null;
  cited: string[];
  suggestion: string;
  limits: string[];
  evidence: { id: string; tool: string; summary: string }[];
}
