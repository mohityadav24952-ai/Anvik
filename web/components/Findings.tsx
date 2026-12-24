import { percent } from "@/lib/text";
import { sameCases, wilson, type Group } from "@/lib/results";

const thousands = (value: number) => `${(value / 1000).toFixed(1)}k`;
const span = (values: number[], show: (v: number) => string) => [...new Set([Math.min(...values), Math.max(...values)].map(show))].join(" to ");

/** Successes as a fraction, with a line that shows how sure the number is. */
function Score({ passed, total }: { passed: number; total: number }) {
  const [low, high] = wilson(passed, total);
  return (
    <div>
      <p className="leading-none"><span className="font-paint text-5xl text-accent sm:text-6xl">{passed}</span> <span className="text-lg">of {total}</span></p>
      <div className="relative mt-3 h-3 max-w-72" role="img" aria-label={`${percent(passed / total)}, likely ${percent(low)} to ${percent(high)}`}>
        <span className="absolute inset-x-0 top-1/2 h-px bg-line" />
        <span className="absolute top-1/2 h-1 -translate-y-1/2 rounded-full bg-soft" style={{ left: `${low * 100}%`, width: `${(high - low) * 100}%` }} />
        <span className="absolute top-0 size-3 -translate-x-1/2 rounded-full bg-accent outline-2 outline-brand" style={{ left: `${(passed / total) * 100}%` }} />
      </div>
    </div>
  );
}

function Amount({ value, share }: { value: string; share: number }) {
  return (
    <div>
      <p className="text-xl font-bold whitespace-nowrap">{value}</p>
      <div aria-hidden className="mt-2 h-2 max-w-72 rounded-full"><div className="h-full rounded-full bg-accent" style={{ width: `${share * 100}%` }} /></div>
    </div>
  );
}

/** The main result first: the same practice cases, solved by one question and by the whole team. */
export function Findings({ groups }: { groups: Group[] }) {
  const pair = sameCases(groups);
  if (!pair) return null;
  const { one, team } = pair;
  const top = (key: "tokens" | "seconds") => Math.max(...one[key], ...team[key]);
  const mean = (values: number[]) => values.reduce((a, b) => a + b, 0) / values.length;
  const teamWins = team.causes[0] / team.causes[1] > one.causes[0] / one.causes[1];
  const rows = [
    { name: "Right cause", a: <Score passed={one.causes[0]} total={one.causes[1]} />, b: <Score passed={team.causes[0]} total={team.causes[1]} /> },
    { name: "Shop recovered", a: <Score passed={one.fixes[0]} total={one.fixes[1]} />, b: <Score passed={team.fixes[0]} total={team.fixes[1]} /> },
    { name: "Tokens per case", a: <Amount value={span(one.tokens, thousands)} share={mean(one.tokens) / top("tokens")} />, b: <Amount value={span(team.tokens, thousands)} share={mean(team.tokens) / top("tokens")} /> },
    { name: "Time per case", a: <Amount value={`${span(one.seconds, (v) => v.toFixed(0))} s`} share={mean(one.seconds) / top("seconds")} />, b: <Amount value={`${span(team.seconds, (v) => v.toFixed(0))} s`} share={mean(team.seconds) / top("seconds")} /> },
  ];
  return (
    <section aria-labelledby="finding" className="pt-8">
      <h2 id="finding" className="max-w-4xl text-4xl sm:text-5xl">{teamWins ? "The team of agents did better" : "A team of agents was not better than one good question"}</h2>
      <p className="mt-4 max-w-3xl text-xl text-soft">Both solved the same normal practice cases with {one.report.engine_label}. The team cost about {Math.round(mean(team.tokens) / mean(one.tokens))} times the tokens. These are few runs, so they are first signs, not a final score.</p>
      <div className="slab ledger mt-8 rounded-lg px-4 py-2 sm:px-8 sm:py-4">
        <div aria-hidden className="hidden grid-cols-[11rem_1fr_1fr] gap-x-8 border-b border-line py-3 text-lg font-bold sm:grid"><span /><span>One question, fixed data</span><span>Team of agents</span></div>
        <dl>
          {rows.map(({ name, a, b }) => (
            <div key={name} className="grid grid-cols-2 gap-x-6 gap-y-3 border-b border-line py-5 last:border-0 sm:grid-cols-[11rem_1fr_1fr] sm:gap-x-8">
              <dt className="col-span-2 text-lg font-semibold sm:col-span-1">{name}</dt>
              <dd><span className="mb-1 block text-base text-soft sm:sr-only">One question</span>{a}</dd>
              <dd><span className="mb-1 block text-base text-soft sm:sr-only">Team</span>{b}</dd>
            </div>
          ))}
        </dl>
      </div>
      <p className="mt-3 text-base text-soft">The line under a score shows where the true rate probably lies (95% interval). The team repeated some cases fewer times{team.unfinished > 0 && `, and ${team.unfinished} of its runs did not finish`}.</p>
    </section>
  );
}

const MODES: [string, string, string][] = [
  ["One question", "Code collects a fixed set of facts. One model answers.", "Cheap and fast. The best choice in the tests so far."],
  ["One agent", "One model chooses its own tools, step by step.", "No second opinion. Not measured with a language model yet."],
  ["Team of agents", "A supervisor, three analysts, a diagnostician and a critic.", "Every claim gets a second opinion. Costs the most."],
  ["Smart", "One question first. The team comes only when the answer is unsure or the fix fails.", "For cases where the first look is not enough."],
];

export function Modes() {
  return (
    <section aria-labelledby="modes" className="pt-10">
      <h2 id="modes" className="text-4xl sm:text-5xl">Four ways to work on a case</h2>
      <dl className="mt-6 border-t-2 border-ink">
        {MODES.map(([name, how, when]) => (
          <div key={name} className="grid gap-x-8 gap-y-1 border-b border-line py-4 md:grid-cols-[11rem_1fr_1fr]"><dt className="text-xl font-bold">{name}</dt><dd>{how}</dd><dd className="text-soft">{when}</dd></div>
        ))}
      </dl>
    </section>
  );
}
