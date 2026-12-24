"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState, type FormEvent } from "react";
import { api } from "@/lib/api";
import { API_URL } from "@/lib/config";
import { ENGINE, STRATEGY } from "@/lib/text";
import type { Engine, Meta, Scenario, Strategy } from "@/lib/types";

/** Good first choices. Ids and titles match shop/shoplite/scenarios.py, so they show before the server is awake. */
const QUICK = [
  ["cfg-timeout", "Checkout fails after a settings change"],
  ["bug-coupon", "Many pages return errors"],
  ["dep-payment", "Payments are failing"],
  ["idx-orders", "Order history is slow"],
] as const;

export function StartRun() {
  const router = useRouter();
  const [data, setData] = useState<{ meta: Meta; scenarios: Scenario[] } | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [scenario, setScenario] = useState<string>(QUICK[0][0]);
  const [engine, setEngine] = useState<Engine>("rules");
  const [strategy, setStrategy] = useState<Strategy>("multi");

  useEffect(() => {
    if (!API_URL) return;
    let stopped = false;
    Promise.all([api.meta(), api.scenarios()])
      .then(([meta, scenarios]) => {
        if (stopped) return;
        setData({ meta, scenarios });
        if (meta.llm_available) setEngine("llm");
      })
      .catch(() => undefined); // The button still works and shows its own error.
    return () => { stopped = true; };
  }, []);

  async function start(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const incident = await api.start({ scenario_id: scenario, engine, strategy });
      router.push(`/incident/${incident.id}`);
    } catch (problem) {
      setError(problem instanceof Error ? problem.message : "The run did not start.");
      setBusy(false);
    }
  }

  if (!API_URL) {
    return (
      <div className="panel grid gap-3 p-4 sm:p-5">
        <h2 className="text-2xl">Watch it work</h2>
        <p>Live runs are switched off on this site. The recordings are complete runs, saved step by step.</p>
        <Link className="button button-main justify-self-start" href="#recordings">See the recordings</Link>
      </div>
    );
  }
  const quick = QUICK.some(([id]) => id === scenario);
  return (
    <form onSubmit={(event) => void start(event)} className="glass glass-on grid gap-3 p-4">
      <fieldset className="grid grid-cols-1 gap-2 min-[420px]:grid-cols-2" disabled={busy}>
        <legend className="mb-2 font-bold">Choose what goes wrong</legend>
        {QUICK.map(([id, title]) => (
          <label key={id} className="choice">
            <input type="radio" name="scenario" className="sr-only" checked={scenario === id} onChange={() => setScenario(id)} />{title}
          </label>
        ))}
      </fieldset>
      {data && (
        <details>
          <summary className="link inline-block py-1">See all {data.scenarios.length} cases and options</summary>
          <div className="mt-2 grid gap-3">
            <label className="grid gap-1">Case
              <select className="field" value={quick ? "" : scenario} onChange={(e) => setScenario(e.target.value || QUICK[0][0])}>
                <option value="">Use the choice above</option>
                {["easy", "medium", "hard"].map((level) => (
                  <optgroup key={level} label={level[0]!.toUpperCase() + level.slice(1)}>
                    {data.scenarios.filter((s) => s.difficulty === level && !QUICK.some(([id]) => id === s.id)).map((s) => <option key={s.id} value={s.id}>{s.title}</option>)}
                  </optgroup>
                ))}
              </select>
            </label>
            <label className="grid gap-1">Who decides?
              <select className="field" value={engine} onChange={(e) => setEngine(e.target.value as Engine)}>
                <option value="llm" disabled={!data.meta.llm_available}>{ENGINE.llm}{data.meta.llm_available ? "" : " (no key on server)"}</option>
                <option value="rules">{ENGINE.rules} (no AI)</option>
              </select>
            </label>
            <label className="grid gap-1">Approach
              <select className="field" value={strategy} onChange={(e) => setStrategy(e.target.value as Strategy)}>
                {Object.entries(STRATEGY).map(([key, name]) => <option key={key} value={key}>{name}</option>)}
              </select>
            </label>
          </div>
        </details>
      )}
      <button className="button button-main w-full text-lg" disabled={busy}>{busy ? "Breaking the shop" : "Break the shop and investigate"}</button>
      <p className="text-sm text-soft" role="status">
        {busy && !data ? "Waking up the server. This can take about a minute." : engine === "llm" ? `A language model decides. Each visitor gets ${data?.meta.visitor_daily_limit} model runs a day.` : "The rules engine decides, without AI. You approve or reject its fix."}
      </p>
      {error && <p role="alert" className="text-bad">{error}</p>}
    </form>
  );
}
