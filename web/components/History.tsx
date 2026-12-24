"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { API_URL } from "@/lib/config";
import { ENGINE, OUTCOME, ago } from "@/lib/text";
import type { Incident } from "@/lib/types";
import { Lamp } from "./Lamp";

function Run({ run }: { run: Incident }) {
  const outcome = OUTCOME[run.outcome ?? ""];
  return (
    <Link href={`/incident/${run.id}`} className="flex min-h-11 items-center gap-3 px-4 py-1.5 hover:bg-inset sm:px-5">
      <Lamp tone={outcome?.tone ?? "wait"} />{outcome?.label}, {ENGINE[run.engine].toLowerCase()}<span className="ml-auto text-soft">{ago(run.created_at)}</span>
    </Link>
  );
}

/** Runs that visitors finished, one entry per incident. It stays hidden until there is something to show. */
export function History() {
  const [runs, setRuns] = useState<Incident[]>([]);
  useEffect(() => {
    if (!API_URL) return;
    let stopped = false;
    api.history().then((found) => { if (!stopped) setRuns(found); }).catch(() => undefined);
    return () => { stopped = true; };
  }, []);
  if (runs.length === 0) return null;
  const cases = Map.groupBy(runs, (run) => run.title);
  return (
    <section className="pt-14" aria-labelledby="history">
      <h2 id="history" className="text-3xl">Latest runs by visitors</h2>
      <ul className="panel mt-4 divide-y divide-line text-base">
        {[...cases].map(([title, found]) => (
          <li key={title}>
            <details>
              <summary className="flex min-h-13 flex-wrap items-center gap-x-4 px-4 py-2 hover:bg-inset sm:px-5"><span className="mr-auto text-lg font-semibold">{title}</span><span className="text-soft">{found.length} {found.length === 1 ? "run" : "runs"}, latest {ago(found[0]!.created_at)}</span></summary>
              <ul className="border-t border-line bg-inset/40 py-1">{found.map((run) => <li key={run.id}><Run run={run} /></li>)}</ul>
            </details>
          </li>
        ))}
      </ul>
    </section>
  );
}
