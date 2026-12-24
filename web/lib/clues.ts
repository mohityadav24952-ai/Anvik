import type { Replay } from "./types";
import { buildView } from "./view";

export interface Clues {
  id: string;
  engine: Replay["incident"]["engine"];
  alert: string;
  log: { id: string; service: string; text: string; count: number };
  diff: { id: string; from: string; to: string; service: string; lines: string[] };
  cause: { category: string; service: string; evidence: string[] };
  fix: { title: string; decided: string };
  proof: { before: number; after: number; limit: number };
}

/** The clues of one recorded run, in the order the agent found them. Nothing here is written by hand. */
export function buildClues(id: string, replay: Replay): Clues | null {
  const { diagnosis, approval, decided, recovery, alert } = buildView(replay.events);
  const all = Object.values(replay.evidence);
  const logs = all.find((e) => e.tool === "search_logs" && (e.data.groups as unknown[]).length > 0);
  const diff = all.find((e) => e.tool === "get_release_diff");
  if (!diagnosis?.service || !approval || !decided || !recovery || !logs || !diff) return null;
  const top = (logs.data.groups as { service: string; example: string; count: number }[])[0]!;
  const release = diff.data as { diff: string; version: string; previous_version: string; service: string };
  return {
    id, engine: replay.incident.engine, alert,
    log: { id: logs.id, service: top.service, text: top.example, count: top.count },
    diff: { id: diff.id, from: release.previous_version, to: release.version, service: release.service, lines: release.diff.split("\n").slice(3) },
    cause: { category: diagnosis.category, service: diagnosis.service, evidence: diagnosis.evidence },
    fix: { title: approval.title, decided },
    proof: { before: recovery.before.error_rate, after: recovery.after.error_rate, limit: recovery.after.slo.max_error_rate },
  };
}
