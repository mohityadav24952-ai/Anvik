"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { api, ApiError } from "@/lib/api";
import type { Incident, RunEvent } from "@/lib/types";
import { Console } from "./Console";

export function LiveRun({ id }: { id: string }) {
  const [incident, setIncident] = useState<Incident | null>(null);
  const [events, setEvents] = useState<RunEvent[]>([]);
  const [error, setError] = useState<ApiError | null>(null);
  const wake = useRef<() => void>(() => {});

  useEffect(() => {
    let stopped = false;
    let last = 0;
    let failures = 0;
    let timer: ReturnType<typeof setTimeout>;
    let busy = false;
    async function poll() {
      if (busy) return;
      busy = true;
      clearTimeout(timer);
      let delay: number | null = 1000;
      try {
        const page = await api.events(id, last);
        if (stopped) return;
        failures = 0;
        setError(null);
        setIncident(page.incident);
        if (page.events.length) {
          last = page.events.at(-1)!.id;
          setEvents((old) => [...old, ...page.events]);
        }
        const full = page.events.length >= 200;
        if (page.incident.status === "finished" && !full) delay = null;
        else if (page.incident.status === "awaiting_approval") delay = 4000;
      } catch (problem) {
        if (stopped) return;
        const known = problem instanceof ApiError ? problem : new ApiError("Something went wrong on this page.", 0);
        setError(known);
        failures += 1;
        delay = known.status === 404 ? null : Math.min(30_000, 1000 * 2 ** failures);
      } finally {
        busy = false;
      }
      if (delay !== null && !stopped) timer = setTimeout(() => void poll(), delay);
    }
    wake.current = () => void poll();
    void poll();
    return () => { stopped = true; clearTimeout(timer); };
  }, [id]);

  const load = useCallback((evidenceId: string) => api.evidence(id, evidenceId), [id]);
  const decide = useCallback(async (hash: string, decision: "approved" | "rejected") => {
    await api.decide(id, hash, decision);
    wake.current();
  }, [id]);

  const problem = error && (
    <p role="alert" className="panel my-4 border-bad px-4 py-3">
      {error.status === 404 ? "This run does not exist, or it is still private. Only the person who started a run can see it before it finishes." : `${error.message} Trying again.`}
    </p>
  );
  if (!incident) return problem || <p role="status" className="py-16 text-xl">Opening the run. A sleeping server can take about a minute.</p>;
  return (
    <>
      {problem}
      <Console incident={incident} events={events} load={load} onDecide={incident.can_approve ? decide : undefined} />
    </>
  );
}
