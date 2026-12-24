import type { ReactNode } from "react";
import type { Incident, RunEvent } from "@/lib/types";
import { CATEGORY, ENGINE, OUTCOME, STRATEGY, percent } from "@/lib/text";
import { buildView, now, type View } from "@/lib/view";
import { buildCrew } from "@/lib/crew";
import { Crew } from "./Crew";
import { DecisionPanel, type Decide } from "./Decision";
import type { LoadEvidence } from "./Evidence";
import { HealthStrip } from "./HealthStrip";
import { Lamp } from "./Lamp";
import { Recovery } from "./Recovery";
import { ServiceMap, ServiceNumbers } from "./ServiceMap";
import { Timeline } from "./Timeline";

interface Props {
  incident: Incident;
  events: RunEvent[];
  load: LoadEvidence;
  onDecide?: Decide;
  controls?: ReactNode;
  heading?: "h1" | "h2";
}

function Facts({ items }: { items: [string, string][] }) {
  return (
    <dl className="panel grid grid-cols-[auto_1fr] gap-x-5 gap-y-1 px-4 py-3 text-sm">
      {items.map(([name, value]) => <div key={name} className="contents"><dt className="text-soft">{name}</dt><dd>{value}</dd></div>)}
    </dl>
  );
}

/** The five steps of every case. A step is done only when an event proves it. */
function Progress({ view }: { view: View }) {
  const steps: [string, boolean][] = [
    ["Alarm", Boolean(view.alert)],
    ["Cause found", Boolean(view.diagnosis) || view.stage === "finished"],
    ["Human decides", Boolean(view.decided)],
    ["Fix applied", Boolean(view.decided) && view.markers.at(-1)?.kind === "fix"],
    ["Proof", Boolean(view.recovery?.healthy)],
  ];
  const current = view.stage === "finished" ? -1 : steps.findIndex(([, done]) => !done);
  return (
    <ol aria-label="Progress" className="grid w-full grid-cols-5 gap-1.5">
      {steps.map(([name, done], i) => (
        <li key={name} aria-current={i === current ? "step" : undefined} className={`text-sm leading-tight sm:text-base ${done || i === current ? "font-bold" : "text-soft"}`}>
          <span className={`track mb-2 block h-2.5 rounded-full ${done ? "bg-good" : i === current ? "lamp-live bg-accent" : "bg-line"}`} />
          {name}<span className="sr-only">{done ? ": done" : i === current ? ": now" : ": not reached"}</span>
        </li>
      ))}
    </ol>
  );
}

/** The control room. It only receives events, so live runs and recorded runs look the same. */
export function Console({ incident, events, load, onDecide, controls, heading: Heading = "h1" }: Props) {
  const view = buildView(events);
  const outcome = view.result ? OUTCOME[view.result.outcome] : undefined;
  const latest = view.windows.at(-1);
  const usage = view.result?.usage;
  const facts: [string, string][] = [
    ["Decisions by", ENGINE[incident.engine]],
    ["Approach", STRATEGY[incident.strategy]],
  ];
  if (view.result && usage) {
    facts.push(["Tool calls", String(view.result.tool_calls)]);
    if (incident.engine === "llm") {
      facts.push(["Tokens", (usage.prompt_tokens + usage.completion_tokens).toLocaleString("en-IN")]);
      if (usage.uncompacted_prompt_tokens) facts.push(["Prompt saved", percent(1 - usage.prompt_tokens / usage.uncompacted_prompt_tokens)]);
    }
    if (incident.resumes > 1) facts.push(["Worker pickups", String(incident.resumes + 1)]);
    const { score } = view.result;
    facts.push(["Real cause", `${CATEGORY[score.expected_category]}${score.expected_service ? ` in ${score.expected_service}` : ""}`]);
    facts.push(["Agent was", score.cause_correct ? "right" : "wrong"]);
  }
  const finished = view.stage === "finished";
  return (
    <article className="room grid grid-cols-1 gap-3 pt-4">
      <header className="slab console-head grid gap-5 rounded-lg px-4 py-5 sm:px-7">
        <div className="flex flex-wrap items-start gap-x-8 gap-y-4">
          <div className="mr-auto min-w-0">
            <Heading className="font-sans text-lg font-medium text-soft">{incident.title}</Heading>
            <p className="mt-1.5 flex items-start gap-3 font-paint text-3xl leading-[1.05] sm:text-5xl" role="status">
              <span className="flex h-[1.05em] items-center"><Lamp tone={outcome?.tone ?? "wait"} live={!finished} /></span>
              {now(events, view)}
            </p>
          </div>
          {controls}
        </div>
        <Progress view={view} />
      </header>
      {/* On a phone the decision comes before the map. On a wide screen the map leads and the decision waits next to it. */}
      <div className="grid grid-cols-1 items-start gap-3 lg:grid-cols-[minmax(0,1fr)_23rem] xl:grid-cols-[minmax(0,1fr)_26rem]">
        <div className="contents lg:grid lg:gap-3">
          {latest && view.slo && view.topology && (
            <section aria-label="Services" className="map-table order-2 overflow-hidden">
              <ServiceMap window={latest} slo={view.slo} topology={view.topology} focus={view.focus} clues={view.clues} label={view.focusLabel} live={!finished} />
              <div className="px-4 pt-2 pb-1"><p className="text-sm text-soft">The lantern is the agent. A number on a sign counts the evidence it read there.</p><ServiceNumbers window={latest} /></div>
            </section>
          )}
          {view.slo && <div className="order-3"><HealthStrip windows={view.windows} slo={view.slo} markers={view.markers} /></div>}
          <section aria-labelledby="did" className="panel order-5 flex max-h-[36rem] flex-col overflow-hidden">
            <h2 id="did" className="border-b border-line px-4 py-3 text-xl">What the agent did</h2>
            {view.alert && <p className="border-b border-line bg-inset px-4 py-3 text-base leading-snug"><span className="font-bold text-bad">Alert.</span> {view.alert}</p>}
            <Timeline events={events} load={load} />
          </section>
        </div>
        <div className="contents lg:grid lg:gap-3">
          <div className="order-1 grid gap-3">
            {view.recovery && <Recovery {...view.recovery} />}
            {view.approval && <DecisionPanel approval={view.approval} decided={view.decided} onDecide={onDecide} />}
            {view.diagnosis && (
              <section className="panel grid gap-2 p-5" aria-labelledby="cause">
                <h2 id="cause" className="text-2xl">{CATEGORY[view.diagnosis.category]}{view.diagnosis.service && ` in ${view.diagnosis.service}`}</h2>
                <p className="break-words">{view.diagnosis.cause}</p>
                {view.diagnosis.evidence.length > 0 && <p className="text-sm text-soft">Based on {view.diagnosis.evidence.join(", ")}. Agent confidence {percent(view.diagnosis.confidence)}.</p>}
              </section>
            )}
          </div>
          <div className="order-4"><Crew members={buildCrew(events, incident.strategy)} /></div>
          <div className="order-6"><Facts items={facts} /></div>
        </div>
      </div>
    </article>
  );
}
