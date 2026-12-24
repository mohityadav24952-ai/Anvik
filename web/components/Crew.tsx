import { ROLE } from "@/lib/text";
import type { Member } from "@/lib/crew";
import { Icon, type IconName } from "./Icon";

export const ROLE_ICON: Record<string, IconName> = {
  supervisor: "team", telemetry: "pulse", change: "branch", data: "data", investigator: "search", bundle: "boxes",
  diagnostician: "search", check: "eye", critic: "scale", remediator: "wrench",
};
const STATE = { working: "Working now", done: "", waiting: "Waiting", unused: "Not needed" } as const;

/** The people on the case. Every state comes from an event of the run, never from a timer. */
export function Crew({ members }: { members: Member[] }) {
  return (
    <section className="panel overflow-hidden" aria-labelledby="crew">
      <h2 id="crew" className="border-b border-line px-4 py-3 text-xl">Who is working on it</h2>
      <ol className="py-1.5">
        {members.map(({ role, state, text }) => (
          <li key={role} className={`crew flex min-h-10 items-center gap-3 px-4 py-1 text-base leading-tight ${state === "working" ? "crew-on" : ""}`}>
            <span className={`socket ${state === "working" ? "text-accent" : state === "done" ? "text-good" : "text-soft opacity-60"}`}><Icon name={state === "done" ? "check" : (ROLE_ICON[role] ?? "search")} className="size-4" /></span>
            <span className={`mr-auto ${state === "working" || state === "done" ? "font-semibold" : "text-soft"}`}>{ROLE[role]}</span>
            <span className={`text-right ${state === "working" ? "font-semibold" : "text-soft"}`}>{state === "working" ? (text.startsWith("Read") ? `${text} so far` : STATE.working) : text || STATE[state]}</span>
          </li>
        ))}
      </ol>
    </section>
  );
}
