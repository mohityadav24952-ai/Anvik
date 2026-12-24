import type { Report } from "./types";

export interface Group {
  key: string;
  hard: boolean;
  report: Report;
  /** Successes and attempts. */
  causes: [number, number];
  fixes: [number, number];
  tokens: number[];
  seconds: number[];
  unfinished: number;
}

/** Adds up the reports of one model and one approach. Easy and hard cases are never mixed. */
export function group(reports: Report[]): Group[] {
  const groups = new Map<string, Group>();
  for (const report of reports) {
    const { summary } = report;
    const hard = report.suite === "hard";
    const key = `${hard ? 1 : 0} ${report.engine_label} ${report.strategy}`;
    const row = groups.get(key) ?? { key, hard, report, causes: [0, 0], fixes: [0, 0], tokens: [], seconds: [], unfinished: 0 };
    row.causes = [row.causes[0] + summary.cause_accuracy.passed, row.causes[1] + summary.cause_accuracy.total];
    row.fixes = [row.fixes[0] + summary.recovery.passed, row.fixes[1] + summary.recovery.total];
    if (summary.median_tokens) row.tokens.push(summary.median_tokens);
    if (summary.median_seconds) row.seconds.push(summary.median_seconds);
    // "llm-hard-smart-qwen-double-payment" finishes a case that "llm-hard-smart-qwen" could not.
    const continues = reports.some((other) => report.name.startsWith(`${other.name}-`));
    row.unfinished += continues ? -summary.cause_accuracy.total : summary.incomplete + (report.planned ?? summary.runs) - summary.runs;
    groups.set(key, row);
  }
  return [...groups.values()].sort((a, b) => a.key.localeCompare(b.key));
}

/** One question and the team, measured with the same model on normal cases. */
export function sameCases(groups: Group[]): { one: Group; team: Group } | null {
  const usable = groups.filter((g) => !g.hard && g.causes[1] > 0 && g.fixes[1] > 0 && g.tokens.length > 0 && g.seconds.length > 0);
  for (const one of usable.filter((g) => g.report.strategy === "oneshot")) {
    const team = usable.find((g) => g.report.strategy === "multi" && g.report.engine_label === one.report.engine_label);
    if (team) return { one, team };
  }
  return null;
}

/** Wilson 95% interval, the same formula as in backend/nidanix/evals/metrics.py. */
export function wilson(passed: number, total: number): [number, number] {
  const z = 1.96;
  const p = passed / total;
  const scale = 1 + z ** 2 / total;
  const middle = (p + z ** 2 / (2 * total)) / scale;
  const half = (z * Math.sqrt((p * (1 - p)) / total + z ** 2 / (4 * total ** 2))) / scale;
  return [Math.max(0, middle - half), Math.min(1, middle + half)];
}
