import Link from "next/link";
import type { CSSProperties, ReactNode } from "react";
import type { Clues } from "@/lib/clues";
import { CATEGORY, percent } from "@/lib/text";

/** Where each pin sits on a wide board, in percent: left, top, card width, tilt in degrees. */
const PINS = [[15, 7, 25, -1.6], [47, 5, 33, 0.8], [82, 8, 32, 1.2], [47, 45, 35, -0.6], [15, 52, 25, 1.4], [82, 54, 30, -1]] as const;
/** Which pins a thread joins: three clues lead to the cause, then the fix and the proof follow. */
const THREADS = [[0, 1], [1, 2], [0, 3], [1, 3], [2, 3], [3, 4], [4, 5]] as const;

function Card({ index, title, note, children, strong = false }: { index: number; title: string; note: ReactNode; children: ReactNode; strong?: boolean }) {
  const [x, y, width, tilt] = PINS[index]!;
  return (
    <li className={`pinned ${strong ? "paper-strong" : "paper"}`} style={{ "--x": `${x}%`, "--y": `${y}%`, "--w": `${width}%`, "--tilt": `${tilt}deg` } as CSSProperties}>
      <span aria-hidden className="pin" />
      <h3 className="text-2xl">{title}</h3>
      <div className="mt-2">{children}</div>
      <p className="mt-3 text-base leading-snug text-soft">{note}</p>
    </li>
  );
}

const Open = ({ id, evidence }: { id: string; evidence: string }) => <Link className="link" href={`/replay/${id}#${evidence}`}>Open evidence {evidence}</Link>;
const Big = ({ children, bad }: { children: ReactNode; bad: boolean }) => <span className={`font-paint text-6xl leading-none tabular-nums ${bad ? "text-bad" : "text-good"}`}>{children}</span>;

/** One solved case as a detective's board. Every card holds a real artefact of the recording. */
export function CaseFile({ clues }: { clues: Clues }) {
  const { log, diff, cause, fix, proof } = clues;
  const approved = fix.decided === "approved";
  return (
    <section className="pt-16" aria-labelledby="case">
      <div className="mb-7 flex flex-wrap items-end justify-between gap-x-10 gap-y-3">
        <div className="max-w-3xl">
          <h2 id="case" className="text-4xl sm:text-5xl">One failure, three clues, one proven fix</h2>
          <p className="mt-3 text-xl text-soft">Follow the red thread. Every line and number here is from one recorded run. Open a clue to see the moment the agent found it.</p>
        </div>
        <Link className="button" href={`/replay/${clues.id}`}>Watch the full run</Link>
      </div>
      <div className="case-board room">
        <div className="case-felt">
        <svg aria-hidden viewBox="0 0 100 100" preserveAspectRatio="none" className="absolute inset-0 hidden size-full lg:block">
          {THREADS.map(([a, b]) => {
            const [[ax, ay], [bx, by]] = [PINS[a], PINS[b]];
            const path = `M${ax} ${ay}Q${(ax + bx) / 2} ${(ay + by) / 2 + 2.5} ${bx} ${by}`;
            return <g key={path} fill="none" strokeLinecap="round"><path d={path} stroke="#000" strokeOpacity={0.35} strokeWidth={4} vectorEffect="non-scaling-stroke" transform="translate(0.2 0.7)" /><path d={path} stroke="#e8463a" strokeWidth={2.5} vectorEffect="non-scaling-stroke" /></g>;
          })}
        </svg>
        <ol className="case-cards">
          <Card index={0} title="The alarm" note={clues.alert}>
            <p className="flex items-end gap-3"><Big bad>{percent(proof.before)}</Big><span className="leading-tight">of requests<br />fail</span></p>
          </Card>
          <Card index={1} title={`The logs point to ${log.service}`} note={<>The same line {log.count} times. <Open id={clues.id} evidence={log.id} /></>}>
            <p className="border-l-4 border-bad bg-inset px-3 py-2 font-mono text-sm leading-relaxed break-words"><strong>{log.service}</strong> {log.text}</p>
          </Card>
          <Card index={2} title={`Release ${diff.to} removed a check`} note={<>{diff.service} {diff.from} to {diff.to}. Without a coupon, this code crashes. <Open id={clues.id} evidence={diff.id} /></>}>
            <pre tabIndex={0} aria-label={`Code change in ${diff.service}`} className="bg-inset py-2 font-mono text-[0.8rem] leading-relaxed whitespace-pre-wrap">
              {diff.lines.map((line, i) => <span key={i} className={`block px-3 ${line.startsWith("-") ? "bg-bad/15 text-bad" : line.startsWith("+") ? "bg-good/15 text-good" : ""}`}>{line}</span>)}
            </pre>
          </Card>
          <Card index={3} strong title="The cause" note={`Based on ${cause.evidence.join(" and ")}. An answer that cites evidence which does not exist is refused.`}>
            <p className="font-paint text-4xl leading-[1.05] text-accent xl:text-5xl">{CATEGORY[cause.category]} in {cause.service}</p>
          </Card>
          <Card index={4} title="The fix" note="Nothing changes before a human agrees, and the approval fits only this exact fix.">
            <p className="text-lg leading-snug">{fix.title}</p>
            <p className={`mt-3 inline-block -rotate-6 border-4 border-double px-4 font-paint text-3xl ${approved ? "border-good text-good" : "border-bad text-bad"}`}>{approved ? "Approved" : "Rejected"}</p>
          </Card>
          <Card index={5} title="The proof" note="Failed requests, measured with new traffic after the fix.">
            <p className="flex flex-wrap items-end gap-x-6 gap-y-2">
              <span><Big bad={proof.before > proof.limit}>{percent(proof.before)}</Big><span className="block text-base">before</span></span>
              <span><Big bad={proof.after > proof.limit}>{percent(proof.after)}</Big><span className="block text-base">after</span></span>
            </p>
          </Card>
        </ol>
        </div>
      </div>
    </section>
  );
}
