import { CATEGORY, percent } from "./text";
import type { Health, MetricWindow, Replay, Service } from "./types";
import { buildView } from "./view";

export interface Beat {
  title: string;
  text: string;
  window: MetricWindow;
  focus: Service | null;
}

export interface StoryData {
  id: string;
  engine: Replay["incident"]["engine"];
  slo: Health["slo"];
  topology: Record<Service, string[]>;
  beats: Beat[];
}

/** Four moments of one recorded run. Every number comes from the recording. */
export function buildStory(id: string, replay: Replay): StoryData | null {
  const { events, incident } = replay;
  const triage = events.find((e) => e.kind === "triage");
  const verified = events.findLast((e) => e.kind === "verified");
  const { approval, diagnosis, slo, topology } = buildView(events);
  const broken = triage?.payload.metrics.at(-1);
  const fixed = verified?.payload.metrics.at(-1);
  if (!broken || !fixed || !verified?.payload.healthy || !approval || !diagnosis?.service || !slo || !topology) return null;
  const slow = broken.error_rate <= slo.max_error_rate;
  const show = (w: MetricWindow) => (slow ? `${Math.round(w.p95_ms)} ms` : percent(w.error_rate));
  const cause = diagnosis.service;
  return {
    id, engine: incident.engine, slo, topology,
    beats: [
      { title: "The shop breaks", text: slow ? `The slowest pages now need ${show(broken)}.` : `${show(broken)} of requests fail.`, window: broken, focus: null },
      { title: "The agent finds the cause", text: `${CATEGORY[diagnosis.category]}, in ${cause}.`, window: broken, focus: cause },
      { title: "A human approves the fix", text: `${approval.title}.`, window: broken, focus: cause },
      { title: "The shop works again", text: `${slow ? "Slowest pages" : "Failed requests"}: ${show(broken)} before, ${show(fixed)} after.`, window: fixed, focus: null },
    ],
  };
}
