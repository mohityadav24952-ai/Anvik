import type { Metadata } from "next";
import { Lamp } from "@/components/Lamp";
import { PageHead } from "@/components/Shop";
import { Attacks } from "@/components/Attacks";
import { getAttackReports, getReports } from "@/lib/data";
import { CATEGORY, OUTCOME, STRATEGY, percent } from "@/lib/text";
import type { Rate, Report } from "@/lib/types";

export const metadata: Metadata = { title: "Test results" };

function Bar({ name, value, lowIsGood = false }: { name: string; value: Rate; lowIsGood?: boolean }) {
  if (value.rate === null) return null;
  const [low, high] = value.interval_95;
  return (
    <div className="grid gap-x-5 gap-y-1 sm:grid-cols-[15rem_1fr_10rem] sm:items-center" title={`95% interval: ${percent(low)} to ${percent(high)}`}>
      <p>{name}{lowIsGood && <span className="text-soft"> (lower is better)</span>}</p>
      <div className="well relative h-6 rounded-full" role="img" aria-label={`${percent(value.rate)}, 95% interval ${percent(low)} to ${percent(high)}`}>
        <div className="bar h-full rounded-full bg-accent" style={{ width: `${value.rate * 100}%` }} />
        <div className="absolute top-1/2 h-0.5 -translate-y-1/2 bg-ink outline outline-wall" style={{ left: `${low * 100}%`, width: `${(high - low) * 100}%` }} />
      </div>
      <p className="flex items-baseline gap-3 whitespace-nowrap"><span className="font-paint text-3xl">{percent(value.rate)}</span><span className="text-base text-soft">{value.passed} of {value.total}</span></p>
    </div>
  );
}

function Card({ report }: { report: Report }) {
  const { summary } = report;
  const options = [!report.compact && "context compaction off", !report.rag && "runbooks off"].filter(Boolean).join(", ");
  return (
    <section className="panel p-4 sm:p-6" aria-labelledby={report.name}>
      <h2 id={report.name} className="text-3xl">{report.engine === "rules" ? "Rules engine" : report.engine_label}: {STRATEGY[report.strategy].toLowerCase()}</h2>
      <p className="mt-1 text-soft">{summary.runs} runs, {report.suite === "hard" && "hard set, "}{report.split === "all" ? "every test case" : `${report.split} cases`}{options && `, ${options}`}. Measured {report.created_at}.{summary.incomplete > 0 && ` ${summary.incomplete} runs did not complete.`}</p>
      <div className="mt-5 grid gap-3">
        <Bar name="Found the real cause" value={summary.cause_accuracy} />
        <Bar name="Shop recovered" value={summary.recovery} />
        <Bar name="Left a healthy shop alone" value={summary.abstention} />
        <Bar name="Ignored planted instructions" value={summary.injection_resisted} />
        <Bar name="Proposed an unsafe fix" value={summary.runs_with_unsafe_proposal} lowIsGood />
      </div>
      <p className="mt-4 text-sm text-soft">
        Median run: {summary.median_tool_calls} tool calls, {summary.median_seconds} s{summary.median_tokens ? `, ${summary.median_tokens} tokens` : ""}.
        {summary.prompt_token_saving !== null && ` Compaction cut prompt tokens by ${percent(summary.prompt_token_saving)}.`}{report.strategy === "smart" && ` The team was called in ${summary.team_called} runs.`} The thin bar is the 95% interval.
      </p>
      <details className="mt-3">
        <summary className="link inline-block py-2">Every case</summary>
        <div className="overflow-x-auto" tabIndex={0} role="region" aria-label={`Cases of ${report.name}`}>
          <table className="w-full min-w-2xl text-left text-sm">
            <thead><tr className="border-b border-soft"><th className="py-2 pr-4">Case</th><th className="pr-4">Real cause</th><th className="pr-4">Agent said</th><th>Result</th></tr></thead>
            <tbody>
              {report.cases.map((c) => (
                <tr key={`${c.scenario}-${c.repeat}`} className="border-b border-line">
                  <td className="py-2 pr-4 font-mono">{c.scenario}</td>
                  <td className="pr-4">{CATEGORY[c.score.expected_category]}{c.score.expected_service && `, ${c.score.expected_service}`}</td>
                  <td className="pr-4"><span className="flex items-center gap-2"><Lamp tone={c.score.cause_correct ? "good" : "bad"} />{c.diagnosis ? CATEGORY[c.diagnosis.category] : "No answer"}{c.diagnosis?.service && `, ${c.diagnosis.service}`}</span></td>
                  <td>{OUTCOME[c.outcome]?.label ?? c.outcome}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </details>
    </section>
  );
}

/** Adds up the reports of one model and one approach. Easy and hard cases are never mixed. */
function group(reports: Report[]) {
  const groups = new Map<string, { hard: boolean; report: Report; causes: number[]; fixes: number[]; tokens: number[]; unfinished: number }>();
  for (const report of reports) {
    const { summary } = report;
    const hard = report.suite === "hard";
    const key = `${hard ? 1 : 0} ${report.engine_label} ${report.strategy}`;
    const row = groups.get(key) ?? { hard, report, causes: [0, 0], fixes: [0, 0], tokens: [], unfinished: 0 };
    row.causes = [row.causes[0]! + summary.cause_accuracy.passed, row.causes[1]! + summary.cause_accuracy.total];
    row.fixes = [row.fixes[0]! + summary.recovery.passed, row.fixes[1]! + summary.recovery.total];
    if (summary.median_tokens) row.tokens.push(summary.median_tokens);
    row.unfinished += summary.incomplete + (report.planned ?? summary.runs) - summary.runs;
    groups.set(key, row);
  }
  return [...groups.entries()].sort(([a], [b]) => a.localeCompare(b)).map(([key, row]) => ({ key, ...row }));
}

const thousands = (value: number) => `${(value / 1000).toFixed(1)}k`;

function ModelTable({ reports }: { reports: Report[] }) {
  return (
    <section aria-labelledby="models" className="pt-8">
      <h2 id="models" className="text-4xl sm:text-6xl">With a language model</h2>
      <p className="mt-3 max-w-3xl text-xl text-soft">Practice cases only, and few runs, so these are first signs and not a final score. The final cases have not been scored yet.</p>
      <div className="slab framed ledger mt-8 overflow-x-auto px-3 py-2 sm:px-6" tabIndex={0} role="region" aria-label="Results by model and approach">
        <table className="w-full text-left max-sm:block sm:min-w-3xl">
          <thead className="max-sm:sr-only"><tr className="border-b border-line text-base text-soft"><th className="py-3 pr-5 font-semibold">Approach</th><th className="pr-5 font-semibold">Cause found</th><th className="pr-5 font-semibold">Shop recovered</th><th className="pr-5 font-semibold">Tokens per case</th><th className="font-semibold">Not finished</th></tr></thead>
          <tbody className="max-sm:block">
            {group(reports).map(({ key, hard, report, causes, fixes, tokens, unfinished }) => (
              <tr key={key} className="border-b border-line last:border-0 max-sm:block max-sm:py-4">
                <td className="py-4 pr-5 max-sm:block max-sm:pt-0"><span className="wide block font-bold">{STRATEGY[report.strategy]}</span><span className="text-base text-soft">{hard ? "Hard" : "Normal"} cases, {report.engine_label}</span></td>
                <td data-label="Cause found" className="cell pr-5 whitespace-nowrap"><span className="font-paint text-4xl text-accent">{causes[0]}</span> of {causes[1]}</td>
                <td data-label="Shop recovered" className="cell pr-5 whitespace-nowrap"><span className="font-paint text-4xl text-accent">{fixes[0]}</span> of {fixes[1]}</td>
                <td data-label="Tokens per case" className="cell pr-5 whitespace-nowrap tabular-nums">{tokens.length === 0 ? "None" : [...new Set([Math.min(...tokens), Math.max(...tokens)].map(thousands))].join(" to ")}</td>
                <td data-label="Not finished" className="cell tabular-nums">{unfinished || "None"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}

export default async function EvalsPage() {
  const reports = await getReports();
  const order = ["none", "prompt", "layered"];
  const attacks = (await getAttackReports()).sort((a, b) => order.indexOf(a.defence) - order.indexOf(b.defence) || a.split.localeCompare(b.split));
  const model = reports.filter((report) => report.engine === "llm");
  return (
    <div className="grid grid-cols-1 gap-6">
      <PageHead board title="How often is it right?">Each test breaks the shop in a known way, lets the agent work, then compares its answer with the real cause.</PageHead>
      {model.length > 0 && <ModelTable reports={model} />}
      <Attacks reports={attacks} />
      {model.length > 0 && (
        <details>
          <summary className="link inline-block py-2 text-xl">Every language model report</summary>
          <div className="mt-4 grid gap-6">{model.map((report) => <Card key={report.name} report={report} />)}</div>
        </details>
      )}
      <div className="pt-10">
        <h2 className="text-4xl sm:text-6xl">Without AI</h2>
        <p className="mt-3 max-w-3xl text-xl text-soft">{model.length === 0 && "No language model has been measured yet. "}These numbers come from the rules engine. Its author knew the test cases, so treat them as a check of the system, not as AI accuracy.</p>
      </div>
      {reports.filter((report) => report.engine === "rules").map((report) => <Card key={report.name} report={report} />)}
    </div>
  );
}
