"use client";

import { useState } from "react";
import type { Health, MetricWindow } from "@/lib/types";
import { isHealthy, type Marker } from "@/lib/view";
import { percent } from "@/lib/text";

interface Props {
  windows: MetricWindow[];
  slo: Health["slo"];
  markers: Marker[];
}

/** One column per minute. Bars are drawn against the limit, so a bar above the line is a failed check. */
export function HealthStrip({ windows, slo, markers }: Props) {
  const [picked, setPicked] = useState<number | null>(null);
  const index = Math.min(picked ?? windows.length - 1, windows.length - 1);
  const window = windows[index];
  if (!window) return null;
  const rows = [
    { name: "Failed requests", limit: slo.max_error_rate, value: (w: MetricWindow) => w.error_rate, show: percent },
    { name: "Slowest 5%", limit: slo.max_p95_ms, value: (w: MetricWindow) => w.p95_ms, show: (v: number) => `${Math.round(v)} ms` },
  ];
  const slots = Math.max(windows.length, 9);
  return (
    <section aria-label="Shop health per minute" className="panel overflow-hidden">
      <div className="grid gap-4 p-4" onMouseLeave={() => setPicked(null)}>
        {rows.map((row) => {
          const top = Math.max(row.limit * 1.6, ...windows.map(row.value));
          const current = row.value(window);
          return (
            <div key={row.name} className="grid gap-x-5 gap-y-1 sm:grid-cols-[9rem_1fr] sm:items-end">
              <div className="flex items-baseline justify-between sm:block">
                <p className="text-soft">{row.name}</p>
                <p className="font-paint text-4xl whitespace-nowrap tabular-nums">{row.show(current)}</p>
                <p className="text-sm text-soft">limit {row.show(row.limit)}</p>
              </div>
              <div className="well relative h-16 overflow-hidden rounded-md px-1">
                <div aria-hidden className="absolute inset-x-0 border-t border-dashed border-soft" style={{ bottom: `${(row.limit / top) * 100}%` }} />
                <div className="grid h-full items-end gap-0.5" style={{ gridTemplateColumns: `repeat(${slots}, minmax(0, 1fr))` }}>
                  {windows.map((w, i) => {
                    const over = row.value(w) > row.limit;
                    return (
                      <div key={w.window} className="flex h-full items-end" onMouseEnter={() => setPicked(i)}>
                        <div className={`bar w-full rounded-t-sm ${over ? "bg-bad" : "bg-good"} ${i === index ? "" : "opacity-60"}`} style={{ height: `max(3px, ${(row.value(w) / top) * 100}%)` }} />
                      </div>
                    );
                  })}
                </div>
              </div>
            </div>
          );
        })}
        <div className="grid gap-x-5 sm:grid-cols-[9rem_1fr]">
          <p className="hidden text-sm text-soft sm:block">Minute</p>
          <div className="grid gap-0.5" style={{ gridTemplateColumns: `repeat(${slots}, minmax(0, 1fr))` }}>
            {windows.map((w, i) => {
              const healthy = isHealthy(w, slo);
              const marker = markers.filter((m) => m.after === i).at(-1);
              return (
                <button key={w.window} type="button" onFocus={() => setPicked(i)} onBlur={() => setPicked(null)} onClick={() => setPicked(i)}
                  aria-label={`Minute ${i + 1}: ${healthy ? "healthy" : "unhealthy"}, ${percent(w.error_rate)} failed, ${Math.round(w.p95_ms)} ms, ${w.probe_failures} synthetic checks failed`}
                  className={`min-h-9 border-t-4 text-sm tabular-nums ${healthy ? "border-good" : "border-bad"} ${i === index ? "bg-inset font-semibold" : ""} ${marker ? "relative before:absolute before:-top-1 before:bottom-0 before:-left-0.5 before:w-0.5 before:bg-ink" : ""}`}>
                  {i + 1}<span className="hidden sm:inline">{healthy ? " ok" : " fail"}</span>
                </button>
              );
            })}
          </div>
        </div>
      </div>
      {(window.probe_failures > 0 || markers.length > 0) && (
        <ul className="border-t border-line bg-inset px-4 py-2 text-sm sm:px-5">
          {markers.map((m, i) => <li key={i}>After minute {m.after}: {m.label}</li>)}
          {window.probe_failures > 0 && <li>{window.probe_failures} synthetic {window.probe_failures === 1 ? "check" : "checks"} failed in minute {index + 1}</li>}
        </ul>
      )}
    </section>
  );
}
