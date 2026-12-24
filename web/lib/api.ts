import { API_URL } from "./config";
import type { Engine, EvidenceDetail, Incident, Meta, RunEvent, Scenario, Strategy, WatchReport, WatchStatus } from "./types";

export class ApiError extends Error {
  constructor(message: string, readonly status: number) {
    super(message);
  }
}

async function request<T>(path: string, options: RequestInit = {}, token?: string | null): Promise<T> {
  const headers: Record<string, string> = {};
  if (options.body) headers["Content-Type"] = "application/json";
  if (token) headers["X-Incident-Token"] = token;
  let response: Response;
  try {
    // A sleeping free server can need about a minute for its first answer.
    response = await fetch(`${API_URL}${path}`, { ...options, headers, cache: "no-store", signal: AbortSignal.timeout(90_000) });
  } catch {
    throw new ApiError("The server did not answer. Check that it is running, then try again.", 0);
  }
  if (!response.ok) {
    const body = (await response.json().catch(() => null)) as { detail?: unknown } | null;
    throw new ApiError(typeof body?.detail === "string" ? body.detail : `The server answered with error ${response.status}.`, response.status);
  }
  return (await response.json()) as T;
}

const tokenKey = (id: string) => `incident-token:${id}`;

export function readToken(id: string): string | null {
  try {
    return localStorage.getItem(tokenKey(id));
  } catch {
    return null;
  }
}

function saveToken(id: string, token: string) {
  try {
    localStorage.setItem(tokenKey(id), token);
  } catch {
    throw new ApiError("Your browser blocks local storage, so this page could not keep the key for your run.", 0);
  }
}

export interface StartOptions {
  scenario_id: string;
  engine: Engine;
  strategy: Strategy;
}

export const api = {
  watchStatus: () => request<WatchStatus>("/api/watch"),
  watchCheck: (token: string) => request<WatchReport>("/api/watch", { method: "POST", body: "{}" }, token),
  meta: () => request<Meta>("/api/meta"),
  scenarios: () => request<Scenario[]>("/api/scenarios"),
  history: () => request<Incident[]>("/api/incidents?limit=8"),
  async start(options: StartOptions) {
    const created = await request<{ incident: Incident; token: string }>("/api/incidents", { method: "POST", body: JSON.stringify(options) });
    saveToken(created.incident.id, created.token);
    return created.incident;
  },
  events: (id: string, after: number) =>
    request<{ incident: Incident; events: RunEvent[] }>(`/api/incidents/${encodeURIComponent(id)}/events?after=${after}`, {}, readToken(id)),
  evidence: (id: string, evidenceId: string) =>
    request<EvidenceDetail>(`/api/incidents/${encodeURIComponent(id)}/evidence/${encodeURIComponent(evidenceId)}`, {}, readToken(id)),
  decide: (id: string, plan_hash: string, decision: "approved" | "rejected") =>
    request(`/api/incidents/${encodeURIComponent(id)}/decision`, { method: "POST", body: JSON.stringify({ plan_hash, decision }) }, readToken(id)),
};
