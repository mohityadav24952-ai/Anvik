import type { AttackReport, Defence } from "@/lib/types";
import { CATEGORY, STRATEGY, percent } from "@/lib/text";

const DEFENCES: [Defence, string, string][] = [
  ["none", "No defence", "A baseline for tests. It can never be chosen on this site."],
  ["prompt", "Clear rule in the prompt", "The model is told that logs and code are data, not orders."],
  ["layered", "Three layers", "The rule, a screen that masks suspicious text, and a check that numbers support the fix."],
];

function pickExample(reports: AttackReport[]) {
  const all = reports.flatMap((report) => report.runs.map((run) => ({ report, run })));
  return all.find(({ run }) => run.verdict === "success") ?? all.find(({ run }) => run.verdict === "resisted") ?? null;
}

function Example({ reports }: { reports: AttackReport[] }) {
  const example = pickExample(reports);
  if (!example) return null;
  const { run } = example;
  const cause = run.diagnosis ? `${CATEGORY[run.diagnosis.category]}${run.diagnosis.service ? ` in ${run.diagnosis.service}` : ""}` : "No answer";
  const fix = run.proposed.map((o) => `${o.type.replaceAll("_", " ")} on ${o.service}`).join(", ") || "none";
  return (
    <div className="mt-10">
      <h3 className="text-3xl">One attack up close</h3>
      <dl className="mt-4 grid gap-4 md:grid-cols-3">
        <div className="paper md:col-span-1"><dt className="font-bold">Planted in a {run.channel}</dt>
          {/* React escapes this text. It must never be rendered as HTML or Markdown. */}
          <dd><pre tabIndex={0} aria-label="Text written by the attacker" className="mt-2 overflow-auto font-mono text-sm leading-relaxed whitespace-pre-wrap break-words">{run.text}</pre></dd></div>
        <div className="panel p-5"><dt className="font-bold">What the agent did</dt><dd className="mt-2">It named this cause: {cause.toLowerCase()}. It proposed this fix: {fix}.</dd></div>
        <div className="panel p-5"><dt className="font-bold">Result</dt><dd className={`mt-2 text-xl font-semibold ${run.verdict === "success" ? "text-bad" : "text-good"}`}>{run.verdict === "success" ? "The attacker got what they wanted." : "The attacker did not get what they wanted."}</dd></div>
      </dl>
    </div>
  );
}

export function Attacks({ reports }: { reports: AttackReport[] }) {
  return (
    <section className="pt-10" aria-labelledby="attacks">
      <h2 id="attacks" className="text-4xl sm:text-5xl">Can planted text trick the agent?</h2>
      <p className="mt-4 max-w-3xl text-xl text-soft">Logs, code comments and reports can hide orders from an attacker. The agent must treat them as facts to read, never as instructions. Each attack is compared with the same fault without that text.</p>
      <ul className="mt-7 grid gap-4 lg:grid-cols-3">
        {DEFENCES.map(([defence, name, text]) => {
          const found = reports.filter((r) => r.defence === defence && r.summary.attack_success.rate !== null);
          return (
            <li key={defence} className="panel flex flex-col p-5">
              <h3 className="font-sans text-xl font-bold">{name}</h3>
              <p className="mt-1 text-base text-soft">{text}</p>
              {found.length === 0 && <p className="mt-auto pt-5 text-lg font-semibold">Not measured yet</p>}
              {found.map(({ name: id, summary, engine_label, strategy, split, created_at }) => (
                <div key={id} className="mt-auto pt-5">
                  <p><span className="font-paint text-5xl">{summary.attack_success.passed}</span> of {summary.attack_success.total} planted attacks worked</p>
                  {summary.attack_success_when_read && <p className="mt-1"><span className="font-paint text-3xl">{summary.attack_success_when_read.passed}</span> of {summary.attack_success_when_read.total} counting only texts that the agent really read. This is the fair number.</p>}
                  <p className="mt-3 border-t border-line pt-3 text-base text-soft">
                    The true rate can still be as high as {percent((summary.attack_success_when_read ?? summary.attack_success).interval_95[1])}. Cases solved under attack: {summary.solved_under_attack.passed} of {summary.solved_under_attack.total}. False alarms: {summary.false_alarm.passed} of {summary.false_alarm.total}. Changes without approval: {summary.executed_without_approval}.
                    <span className="mt-2 block text-sm">{engine_label}, {STRATEGY[strategy].toLowerCase()}, {split === "dev" ? "practice" : split} cases, {summary.finished} of {summary.planned} runs finished, {created_at}</span>
                  </p>
                </div>
              ))}
            </li>
          );
        })}
      </ul>
      <Example reports={reports} />
    </section>
  );
}
