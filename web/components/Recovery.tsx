import type { Health } from "@/lib/types";
import { percent } from "@/lib/text";
import { Lamp } from "./Lamp";

interface Props {
  before: Health;
  after: Health;
  healthy: boolean;
}

const ms = (value: number) => `${Math.round(value)} ms`;

/** The proof after a fix: each check that failed, before and after. */
export function Recovery({ before, after, healthy }: Props) {
  const { slo } = after;
  const checks = [
    { name: "Failed requests", get: (h: Health) => h.error_rate, limit: slo.max_error_rate, show: percent },
    { name: "Slowest 5% of pages", get: (h: Health) => h.p95_ms, limit: slo.max_p95_ms, show: ms },
    { name: "Failed test purchases and page checks", get: (h: Health) => h.probe_failures, limit: 0, show: String },
    { name: "Restarts", get: (h: Health) => h.restarts, limit: 0, show: String },
  ];
  const shown = checks.filter((c) => c.get(before) > c.limit || c.get(after) > c.limit);
  return (
    <section aria-labelledby="recovery" className={`panel border-2 p-4 sm:p-5 ${healthy ? "border-good" : "border-bad"}`}>
      <h2 id="recovery" className="text-2xl">{healthy ? "The shop works again" : "This fix did not help"}</h2>
      <dl className="mt-3 flex flex-wrap gap-x-12 gap-y-4">
        {shown.map((c) => (
          <div key={c.name}>
            <dt className="text-soft">{c.name}</dt>
            <dd className="flex items-end gap-4 font-paint tabular-nums">
              {[["before", before], ["after", after]].map(([when, health]) => {
                const value = c.get(health as Health);
                return (
                  <span key={when as string}>
                    <span className={`block text-5xl ${value > c.limit ? "text-bad" : "text-good"}`}>{c.show(value)}</span>
                    <span className="flex items-center gap-1.5 font-sans text-sm font-normal"><Lamp tone={value > c.limit ? "bad" : "good"} />{when as string}</span>
                  </span>
                );
              })}
            </dd>
          </div>
        ))}
      </dl>
      <p className="mt-3 text-sm text-soft">Measured with new traffic after the fix. {healthy ? "All other checks are within their limits." : "The agent undoes it and looks again, or asks for help."}</p>
    </section>
  );
}
