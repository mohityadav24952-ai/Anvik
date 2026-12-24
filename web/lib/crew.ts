import { CATEGORY, ROLE } from "./text";
import type { RunEvent, Strategy } from "./types";

export interface Member {
  role: string;
  state: "working" | "done" | "waiting" | "unused";
  /** The last thing this role did. Empty until it did something. */
  text: string;
}

const TEAM = ["supervisor", "telemetry", "change", "data"];
const CREW: Record<Strategy, string[]> = {
  multi: [...TEAM, "diagnostician", "critic", "remediator"],
  single: ["investigator", "diagnostician", "remediator"],
  oneshot: ["bundle", "diagnostician", "remediator"],
  smart: ["bundle", "diagnostician", "check", "critic", "remediator"],
};

/** Who works on the case now, and what each role did so far. It follows the order of the workflow in backend/nidanix/agent/workflow.py. */
export function buildCrew(events: RunEvent[], strategy: Strategy): Member[] {
  let roles = CREW[strategy];
  let active: string | null = null;
  const text: Record<string, string> = {};
  const read: Record<string, number> = {};
  const lead = () => (roles.includes("supervisor") ? "supervisor" : roles[0]!);
  for (const event of events) {
    switch (event.kind) {
      case "triage":
      case "undone":
      case "kept":
        active = lead();
        break;
      case "team_called":
        if (!roles.includes("supervisor")) roles = [roles[0]!, ...TEAM, ...roles.slice(1)];
        active = "supervisor";
        break;
      case "evidence": {
        const { agent } = event.payload;
        if (!roles.includes(agent)) break;
        read[agent] = (read[agent] ?? 0) + 1;
        text[agent] = `Read ${read[agent]} ${read[agent] === 1 ? "thing" : "things"}`;
        active = agent === "bundle" ? "diagnostician" : agent === "check" ? "critic" : agent;
        break;
      }
      case "decision": {
        const { role, answer } = event.payload;
        if (role === "supervisor") {
          active = answer.next === "diagnose" ? "diagnostician" : String(answer.next);
          text[role] = answer.next === "diagnose" ? "Has enough evidence" : `Sent the ${ROLE[active]?.toLowerCase() ?? active}`;
        } else if (role === "diagnostician") {
          text[role] = `${CATEGORY[String(answer.category)]}${answer.service ? ` in ${String(answer.service)}` : ""}`;
          active = roles.includes("check") && !text.check ? "check" : roles.includes("critic") ? "critic" : "remediator";
        } else if (role === "critic") {
          text[role] = answer.accepted ? "Agrees with the cause" : "Is not convinced";
          active = answer.accepted ? "remediator" : lead();
        } else if (role === "remediator") {
          text[role] = answer.operation ? "Chose one fix" : "Found no safe fix";
          active = null;
        } else if (answer.action !== "tool") {
          active = roles.includes("supervisor") ? "supervisor" : "diagnostician";
        }
        break;
      }
      case "approval_requested":
      case "approval_decided":
      case "executed":
      case "verified":
      case "fix_blocked":
      case "finished":
        active = null;
        break;
    }
  }
  const over = events.at(-1)?.kind === "finished";
  return roles.map((role) => ({ role, text: text[role] ?? "", state: role === active ? "working" : text[role] ? "done" : over ? "unused" : "waiting" }));
}
