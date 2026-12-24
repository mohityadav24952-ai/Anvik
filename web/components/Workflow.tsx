import type { ReactNode } from "react";
import { Icon, type IconName } from "./Icon";

const Arrow = () => <span aria-hidden className="flow-arrow" />;

/** `tag` is the name this part has in the code: a workflow step, a server or a module. */
function Node({ icon, name, tag, children, strong = false }: { icon: IconName; name: string; tag: string; children: ReactNode; strong?: boolean }) {
  return (
    <div className={`node ${strong ? "node-strong" : ""}`}>
      <h3 className="flex items-center gap-2.5 font-sans text-lg leading-tight font-bold"><Icon name={icon} className="size-5 text-accent" />{name}</h3>
      <p className="mt-1.5 text-base leading-snug text-soft">{children}</p>
      <code className="tag">{tag}</code>
    </div>
  );
}

/** How the agents hand work to each other. The arrows are the edges of the real workflow graph. */
export function TeamFlow() {
  return (
    <div className="map-board mt-9"><div className="dots p-4 sm:p-7">
      <div className="flow flow-loose">
        <Node icon="team" name="Supervisor" tag="supervise">Decides who looks next, and at what.</Node>
        <Arrow />
        <div className="grid gap-3">
          <Node icon="pulse" name="Telemetry analyst" tag="investigate">Reads metrics, logs and single requests.</Node>
          <Node icon="branch" name="Change analyst" tag="investigate">Reads releases, settings and code.</Node>
          <Node icon="data" name="Data analyst" tag="investigate">Reads the schema and slow queries.</Node>
        </div>
        <Arrow />
        <div className="grid gap-3">
          <Node icon="search" name="Diagnostician" tag="diagnose">Names one cause and must cite evidence.</Node>
          <Node icon="scale" name="Critic" tag="critique">Tries to prove that cause wrong.</Node>
        </div>
        <Arrow />
        <Node icon="wrench" name="Fix planner" tag="plan_fix">Picks one of seven allowed repairs, or none.</Node>
        <Arrow />
        <Node icon="hand" name="You" tag="approval" strong>Approve or reject that exact change.</Node>
      </div>
      <p className="mt-6 flex items-start gap-2.5 border-t border-line pt-4 text-base text-soft"><Icon name="undo" className="mt-0.5 size-5" />Each analyst reports back to the supervisor. If the critic is not convinced, the case goes back to the supervisor once.</p>
    </div></div>
  );
}

function Layer({ title, text, children }: { title: string; text: string; children: ReactNode }) {
  return (
    <li className="grid gap-x-10 gap-y-5 border-t border-line py-8 first:border-0 lg:grid-cols-[17rem_minmax(0,1fr)]">
      <div><h3 className="text-3xl">{title}</h3><p className="mt-2 text-base text-soft">{text}</p></div>
      {children}
    </li>
  );
}

/** The system in three layers: thinking, the limits around it, and the guarded way to a change. */
export function Architecture() {
  return (
    <div className="mt-9">
      <div aria-hidden className="awning" />
      <div className="panel rounded-t-none border-t-0"><ol className="dots px-4 sm:px-8">
        <Layer title="Investigate" text="A LangGraph workflow. Every step is saved, so a new worker can continue it.">
          <div className="flow">
            <Node icon="team" name="Supervisor" tag="supervise">Chooses where to look</Node><Arrow />
            <Node icon="pulse" name="Three analysts" tag="investigate">Collect evidence</Node><Arrow />
            <Node icon="search" name="Diagnostician" tag="diagnose">Names the cause</Node><Arrow />
            <Node icon="scale" name="Critic" tag="critique">Challenges it</Node>
          </div>
        </Layer>
        <Layer title="Know and limit" text="What the agent can use, and what keeps it honest and free to run.">
          <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
            <Node icon="eye" name="MCP read server" tag="nidanix-observe">Metrics, logs, code, database. It cannot change anything.</Node>
            <Node icon="book" name="Runbooks, by RAG" tag="nidanix.rag">Advice from known problems. Never counts as evidence.</Node>
            <Node icon="branch" name="Model router" tag="nidanix.llm.router">Groq, Gemini or OpenRouter, each within its free limit.</Node>
            <Node icon="scale" name="Rules engine" tag="nidanix.agent.rules">Makes the same choices without AI when limits run out.</Node>
          </div>
        </Layer>
        <Layer title="Change safely" text="The only way to a change. A model cannot skip a step.">
          <div className="flow">
            <Node icon="hand" name="Human approval" tag="plan_hash" strong>Fits one exact change</Node><Arrow />
            <Node icon="shield" name="MCP write server" tag="nidanix-operate">Checks the approval itself</Node><Arrow />
            <Node icon="data" name="One-time key" tag="run_id:fix:attempt">Applied once, even after a crash</Node><Arrow />
            <Node icon="check" name="Proof" tag="verify">New traffic must succeed</Node>
          </div>
        </Layer>
      </ol></div>
      <p className="mt-4 text-base text-soft">Built with Python, FastAPI, LangGraph, MCP, PostgreSQL, Next.js, TypeScript and GitHub Actions. Tested with 26 known faults, 10 harder ones and 24 planted attacks.</p>
    </div>
  );
}
