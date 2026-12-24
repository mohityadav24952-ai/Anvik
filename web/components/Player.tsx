"use client";

import { useCallback, useEffect, useState } from "react";
import type { Replay, RunEvent } from "@/lib/types";
import { Console } from "./Console";

const PAUSE: Partial<Record<RunEvent["kind"], number>> = { triage: 1800, approval_requested: 3000, executed: 1500, verified: 2000, decision: 700 };

/** Plays a recorded run. No backend and no model quota is needed. */
export function Player({ replay, heading, start = 1 }: { replay: Replay; heading?: "h1" | "h2"; start?: number }) {
  const total = replay.events.length;
  const [position, setPosition] = useState(Math.min(start, total));
  const [playing, setPlaying] = useState(false);
  const [speed, setSpeed] = useState(1);
  const running = playing && position < total;

  // A link such as /replay/bug-coupon#E3 opens the moment when that evidence was found.
  useEffect(() => {
    const at = replay.events.findIndex((e) => e.kind === "evidence" && e.payload.id === location.hash.slice(1));
    if (at > 0) setPosition(at + 1);
  }, [replay]);

  useEffect(() => {
    if (!running) return;
    const current = replay.events[position - 1];
    const timer = setTimeout(() => setPosition((p) => p + 1), ((current && PAUSE[current.kind]) ?? 1000) / speed);
    return () => clearTimeout(timer);
  }, [running, position, speed, replay]);

  const load = useCallback(async (id: string) => {
    const detail = replay.evidence[id];
    if (!detail) throw new Error("This recording does not contain that evidence.");
    return detail;
  }, [replay]);

  function toggle() {
    if (position >= total) setPosition(start);
    setPlaying(!running);
  }

  const controls = (
    <div className="flex w-full flex-wrap items-center gap-3 lg:w-auto">
      <button type="button" className="button button-main min-w-28" onClick={toggle}>{running ? "Pause" : position >= total ? "Play again" : "Play"}</button>
      <label className="flex min-w-24 flex-1 items-center gap-3">
        <span className="sr-only">Step in the recording</span>
        <input type="range" min={1} max={total} value={position} aria-valuetext={`Step ${position} of ${total}`} className="h-11 w-full accent-accent lg:w-52"
          onChange={(event) => { setPlaying(false); setPosition(Number(event.target.value)); }} />
      </label>
      <button type="button" className="button tabular-nums" aria-label={`Speed ${speed} times. Change speed`} onClick={() => setSpeed(speed === 4 ? 1 : speed * 2)}>{speed}x</button>
    </div>
  );
  return <Console incident={replay.incident} events={replay.events.slice(0, position)} load={load} controls={controls} heading={heading} />;
}
