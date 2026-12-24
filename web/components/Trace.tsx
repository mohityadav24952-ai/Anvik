"use client";

import Link from "next/link";
import { useEffect, useRef, useState, type ReactNode } from "react";
import type { Clues } from "@/lib/clues";
import type { StoryData } from "@/lib/story";
import { percent } from "@/lib/text";
import type { Approval } from "@/lib/types";
import { ServiceMap } from "./ServiceMap";

/** The operations of backend/nidanix/operations.py. */
const ALLOWED: [string, string][] = [
  ["rollback_deployment", "go back to the previous release"], ["set_config", "change one setting"], ["create_index", "add a missing index"], ["run_migration", "run one known migration"],
  ["restart_service", "restart one service"], ["enable_fallback", "use the built-in fallback"], ["apply_patch", "replace one piece of code"],
];

function Diff({ lines }: { lines: string[] }) {
  return <>{lines.map((line, i) => <span key={i} className={`block px-4 ${line.startsWith("-") ? "diff-out" : line.startsWith("+") ? "diff-in" : ""}`}>{line}</span>)}</>;
}

function Output({ from, children }: { from: string; children: ReactNode }) {
  return (
    <figure className="output">
      <figcaption>{from}</figcaption>
      <pre tabIndex={0} aria-label={from}>{children}</pre>
    </figure>
  );
}

function More({ title, children }: { title: string; children: ReactNode }) {
  return <details className="mt-3"><summary className="link inline-block py-1 font-semibold">{title}</summary>{children}</details>;
}

/** One recorded run, told in five steps. The map beside them always shows the shop at the step that is being read. */
export function Trace({ clues, story, approval }: { clues: Clues; story: StoryData; approval: Approval }) {
  const [active, setActive] = useState(0);
  const list = useRef<HTMLOListElement>(null);
  useEffect(() => {
    const items = [...(list.current?.children ?? [])];
    const watcher = new IntersectionObserver((entries) => {
      for (const entry of entries) if (entry.isIntersecting) setActive(items.indexOf(entry.target));
    }, { rootMargin: "-42% 0px -57% 0px" });
    items.forEach((item) => watcher.observe(item));
    return () => watcher.disconnect();
  }, []);

  const { log, diff, cause, proof } = clues;
  const [broken, found, , healed] = story.beats as [StoryData["beats"][0], StoryData["beats"][0], StoryData["beats"][0], StoryData["beats"][0]];
  const steps: { name: string; who: string; text: string; now: string; label: string; output: ReactNode }[] = [
    {
      name: "Investigate", who: "Three analysts, read-only tools", label: "",
      text: "A supervisor sends specialists to read metrics, logs, recent changes, code and the database. Their tools cannot change anything.",
      now: `${percent(proof.before)} of requests fail. The agent is still looking.`,
      output: <Output from={`search_logs, saved as evidence ${log.id}`}><span className="block px-4">{log.service}  {log.count} times{"\n"}{log.text}</span></Output>,
    },
    {
      name: "Find the cause", who: "Diagnostician, then critic", label: "cause",
      text: "The diagnostician names one cause and must cite evidence. The critic tries to prove it wrong and can send the team back once.",
      now: `Several services fail, but the cause is in ${cause.service}.`,
      output: (
        <>
          <Output from={`Diagnosis, citing ${cause.evidence.join(" and ")}`}><span className="block px-4">service   {cause.service}{"\n"}category  {cause.category}</span></Output>
          <More title="See the code change it read"><Output from={`get_release_diff, ${diff.service} ${diff.from} to ${diff.to}`}><Diff lines={diff.lines} /></Output></More>
        </>
      ),
    },
    {
      name: "Propose a repair", who: "Fix planner, seven allowed operations", label: "repair",
      text: "The agent picks one operation from a short list, or says that it found no safe fix. It cannot run commands of its own.",
      now: `One proposal for ${approval.operation.service}. Nothing has changed yet.`,
      output: (
        <>
          <Output from="Proposed operation"><span className="block px-4">{JSON.stringify(approval.operation, null, 2)}</span></Output>
          <More title="See all seven allowed operations">
            <ul className="mt-2 grid gap-1 text-base">{ALLOWED.map(([name, text]) => <li key={name} className={name === approval.operation.type ? "font-semibold" : ""}><code className="font-mono text-sm">{name}</code>, {text}{name === approval.operation.type && " (chosen here)"}</li>)}</ul>
          </More>
        </>
      ),
    },
    {
      name: "Ask a human", who: "Approval gate", label: "waiting",
      text: "You see the exact change and approve or reject it. The approval fits this one plan, so a changed plan needs a new one.",
      now: "The run is paused. The shop stays broken until a human decides.",
      output: <Output from="Approval for one exact plan"><span className="block px-4">plan      {approval.plan_hash.slice(0, 16)}{"\n"}change    {approval.title}{"\n"}decision  {clues.fix.decided}</span></Output>,
    },
    {
      name: "Prove the recovery", who: "Fresh traffic, undo if it did not help", label: "",
      text: "The fix is applied once and new traffic is sent. A fix that did not help is undone, and the agent tries again or hands over to a human.",
      now: `${percent(proof.after)} of requests fail. All four services work again.`,
      output: (
        <>
          <Output from="Health before and after"><span className="diff-out block px-4">- failed requests  {percent(proof.before)}</span><span className="diff-in block px-4">+ failed requests  {percent(proof.after)}   (limit {percent(proof.limit)})</span></Output>
          <p className="mt-6 flex flex-wrap items-center gap-x-6 gap-y-3"><Link className="button button-main inline-flex items-center" href="/">Break the shop yourself</Link><Link className="link font-semibold" href={`/replay/${clues.id}`}>Replay this whole run</Link></p>
        </>
      ),
    },
  ];
  const step = steps[active]!;
  const scene = active === 0 ? broken : active === 4 ? healed : found;

  return (
    <div className="trace">
      <figure className="trace-map">
        <div className="map-table overflow-hidden">
          <p className="trace-now"><span className="font-bold">Step {active + 1}</span> {step.now}</p>
          <ServiceMap window={scene.window} slo={story.slo} topology={story.topology} focus={scene.focus} label={step.label} live quiet />
          <ul className="legend">
            <li><i className="legend-lantern" />Lantern: the agent</li>
            <li><i className="legend-dot legend-bad" />Failing service</li>
            <li><i className="legend-dot legend-good" />Healthy service</li>
            <li><i className="legend-road" />One service calls another</li>
          </ul>
        </div>
        <figcaption className="mt-3 text-base text-soft">Every value comes from one <Link className="link text-ink" href={`/replay/${clues.id}`}>recorded run</Link>. {clues.engine === "rules" ? "The rules engine made its decisions, not a language model, and the test program gave the approval." : "A language model made its decisions."} Point at a sign, or tap it, to see what the service does.</figcaption>
      </figure>
      <ol ref={list} className="spine">
        {steps.map((s, i) => (
          <li key={s.name} className={i === active ? "spine-on" : i < active ? "spine-done" : ""} aria-current={i === active ? "step" : undefined}>
            <span aria-hidden className="spine-number">{i + 1}</span>
            <h3 className="text-3xl sm:text-4xl">{s.name}</h3>
            <p className="mt-1.5 font-semibold text-accent">{s.who}</p>
            <p className="mt-2 max-w-xl text-soft">{s.text}</p>
            {s.output}
          </li>
        ))}
      </ol>
    </div>
  );
}
