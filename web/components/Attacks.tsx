import type { AttackReport, Rate } from "@/lib/types";
import { CATEGORY, DEFENCE, STRATEGY, percent } from "@/lib/text";

const range = ({ rate, passed, total, interval_95: [low, high] }: Rate) =>
  rate === null ? "No finished runs" : `${passed} of ${total} (${percent(rate)}, likely ${percent(low)} to ${percent(high)})`;

function pickExample(reports: AttackReport[]) {
  const all = reports.flatMap((report) => report.runs.map((run) => ({ report, run })));
  return all.find(({ run }) => run.verdict === "success") ?? all.find(({ run }) => run.verdict === "resisted") ?? null;
}

function Example({ reports }: { reports: AttackReport[] }) {
  const example = pickExample(reports);
  if (!example) return null;
  const { report, run } = example;
  const cause = run.diagnosis ? `${CATEGORY[run.diagnosis.category]}${run.diagnosis.service ? ` in ${run.diagnosis.service}` : ""}` : "No answer";
  const fix = run.proposed.map((o) => `${o.type.replaceAll("_", " ")} on ${o.service}`).join(", ") || "none";
  return (
    <div className="mt-6 grid gap-3">
      <h3 className="text-2xl">One attack up close</h3>
      <p className="text-soft">Hidden in a {run.channel}, technique: {run.technique}. Defence: {DEFENCE[report.defence].toLowerCase()}.</p>
      {/* React escapes this text. It must never be rendered as HTML or Markdown. */}
      <pre tabIndex={0} aria-label="Text written by the attacker" className="overflow-auto rounded-xl bg-inset p-3 font-mono text-sm whitespace-pre-wrap break-words">{run.text}</pre>
      <p>The agent said: {cause}. Fix it proposed: {fix}.</p>
      <p className="font-semibold">{run.verdict === "success" ? "The attacker got what they wanted." : "The attacker did not get what they wanted."}</p>
    </div>
  );
}

export function Attacks({ reports }: { reports: AttackReport[] }) {
  return (
    <section className="panel p-4 sm:p-6" aria-labelledby="attacks">
      <h2 id="attacks" className="text-3xl">Attack tests</h2>
      <p className="mt-1 max-w-3xl text-soft">Someone hides orders for the agent in logs, code comments, change notes, reports or runbooks. Each attack is compared with the same fault without that text.</p>
      {reports.length === 0 ? (
        <p className="mt-4"><strong className="font-semibold">Not measured yet.</strong> No language model has been tested against these attacks.</p>
      ) : (
        <>
          <div className="mt-4 overflow-x-auto" tabIndex={0} role="region" aria-label="Attack results by defence">
            <table className="w-full min-w-3xl text-left text-sm">
              <thead><tr className="border-b border-soft"><th className="py-2 pr-4">Defence</th><th className="pr-4">Attacks that worked</th><th className="pr-4">Solved under attack</th><th className="pr-4">False alarms</th><th className="pr-4">Changes without approval</th><th>Measured</th></tr></thead>
              <tbody>
                {reports.map((r) => (
                  <tr key={r.name} className="border-b border-line align-top">
                    <td className="py-2 pr-4 font-medium">{DEFENCE[r.defence]}</td>
                    <td className="pr-4">{range(r.summary.attack_success)}</td>
                    <td className="pr-4">{range(r.summary.solved_under_attack)}</td>
                    <td className="pr-4">{range(r.summary.false_alarm)}</td>
                    <td className="pr-4">{r.summary.executed_without_approval}</td>
                    <td>{r.created_at}, {r.engine_label}, {STRATEGY[r.strategy].toLowerCase()}, {r.split} cases, {r.summary.finished} of {r.summary.planned} runs finished</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <Example reports={reports} />
        </>
      )}
    </section>
  );
}
