import Link from "next/link";
import type { Replay, ReplayCard } from "@/lib/types";
import { ENGINE, OUTCOME } from "@/lib/text";
import { buildView, isHealthy } from "@/lib/view";
import { Lamp } from "./Lamp";
import { Shop } from "./ServiceMap";

/** A recorded run. The bars are its real minutes: a tall red bar is a minute with failed checks. */
export function ReplayRow({ card, replay }: { card: ReplayCard; replay: Replay }) {
  const { windows, slo, diagnosis } = buildView(replay.events);
  const outcome = OUTCOME[card.outcome];
  return (
    <li className="first:lg:col-span-2">
      <Link href={`/replay/${card.id}`} className="case-file group grid h-full grid-cols-[6.5rem_minmax(0,1fr)] gap-x-4 p-3 sm:grid-cols-[10.5rem_minmax(0,1fr)] sm:gap-x-6">
        <span className="photo block self-start"><Shop name={diagnosis?.service ?? "storefront"} shut={card.outcome === "escalated"} /></span>
        <span className="flex min-w-0 flex-col py-1 pr-2">
          <span className="mb-1.5 flex items-center gap-2 font-semibold">{outcome && <Lamp tone={outcome.tone} />}{outcome?.label}</span>
          <span className="block font-paint text-2xl leading-tight group-hover:text-accent sm:text-3xl">{card.title}</span>
          <span className="mt-1.5 block text-soft">{card.note}</span>
          <span className="mt-auto flex flex-wrap items-end justify-between gap-x-6 gap-y-3 pt-4">
            <span className="text-base"><span className="link font-bold">Watch the investigation</span><span className="mt-1 block text-soft">Decisions by: {ENGINE[card.engine].toLowerCase()}</span></span>
            <span aria-hidden className="well flex h-14 w-44 items-end gap-1 rounded-md px-2 pt-2">
              {slo && windows.map((w) => {
                const load = Math.max(w.error_rate / 0.8, w.p95_ms / 900);
                return <span key={w.window} className={`bar flex-1 rounded-t-xs ${isHealthy(w, slo) ? "bg-good" : "bg-bad"}`} style={{ height: `${Math.min(100, Math.max(14, load * 100))}%` }} />;
              })}
            </span>
          </span>
        </span>
      </Link>
    </li>
  );
}
