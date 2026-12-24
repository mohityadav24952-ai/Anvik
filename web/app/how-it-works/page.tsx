import type { Metadata } from "next";
import Link from "next/link";
import { PageHead } from "@/components/Shop";
import { TeamFlow } from "@/components/Workflow";
import { ServiceMap } from "@/components/ServiceMap";
import { getReplay } from "@/lib/data";
import { buildStory } from "@/lib/story";

export const metadata: Metadata = { title: "How it works" };

const STEPS: [string, string][] = [
  ["Investigate", "A supervisor sends specialists to read metrics, logs, recent changes, code and the database. They can only read."],
  ["Find the cause", "A diagnostician names one cause and must cite evidence. A critic tries to prove it wrong and can send the team back once."],
  ["Propose a repair", "The agent picks one change from a short list of seven allowed operations, or says that it found no safe fix."],
  ["Ask a human", "You see the exact change and approve or reject it. Nothing changes before that."],
  ["Prove the recovery", "The fix is applied once, and the shop takes new traffic. A fix that did not help is undone. Then the agent tries again or hands over to a human."],
];

/** What the automatic test test_killed_process_right_after_the_fix does and checks. */
const CRASH: [string, string][] = [
  ["The fix is applied", "A human approved it, and the shop has the new setting."],
  ["The process is killed", "A real process dies before it can save that the fix was done."],
  ["Another worker takes over", "The lease of the dead worker ends, and a new one loads the last saved step."],
  ["The fix is not repeated", "The one-time key is already used. The new worker goes on to the proof."],
];

const PROMISES = [
  ["A crash does not lose the run", "Every step is saved in the database. When a worker disappears, its lease ends and another worker continues from the last step."],
  ["A log line cannot give orders", "Text found in logs or code is marked as data. More importantly, no text can create an approval, and nothing changes without one."],
  ["Changed plans need a new approval", "An approval belongs to one exact change. If anything in the plan is different, the approval does not fit any more."],
  ["Generated code never sees a key", "The shop runs in a separate process with an empty environment. On a hosted server, code written by a model runs only in a job without secrets."],
  ["Long evidence does not overflow", "Full tool answers stay in the database. Prompts get short facts with numbers like E3, newest in most detail."],
] as const;

export default async function HowItWorks() {
  const replay = await getReplay("bug-coupon");
  const story = replay && buildStory("bug-coupon", replay);
  const cause = story?.beats.find((beat) => beat.focus);
  return (
    <div className="grid grid-cols-1 gap-20">
      <PageHead title="From failure to proven recovery">The patient is a small online shop with four services and a real SQL database. We break it on purpose, so we always know the true cause and can check the agent&apos;s answer.</PageHead>
      <section aria-labelledby="steps" className="grid gap-12 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
        <h2 id="steps" className="sr-only">The five steps</h2>
        <ol>
          {STEPS.map(([name, text], i) => (
            <li key={name} className="grid grid-cols-[3.5rem_1fr] border-t-2 border-ink py-5 sm:grid-cols-[6rem_1fr]">
              <span className="font-paint text-6xl leading-none text-accent sm:text-7xl">{i + 1}</span>
              <div><h3 className="text-3xl">{name}</h3><p className="mt-1 max-w-xl text-soft">{text}</p></div>
            </li>
          ))}
        </ol>
        {story && cause && (
          <figure className="map-table overflow-hidden lg:sticky lg:top-28 lg:self-start">
            <ServiceMap window={cause.window} slo={story.slo} topology={story.topology} focus={cause.focus} label="cause" live />
            <figcaption className="px-5 py-4 text-center">Several services fail, but only one is the cause. From a <Link className="link text-ink" href={`/replay/${story.id}`}>recorded run</Link>.</figcaption>
          </figure>
        )}
      </section>
      <section aria-labelledby="team">
        <h2 id="team" className="text-4xl sm:text-5xl">Meet the investigation team</h2>
        <p className="mt-4 max-w-3xl text-xl text-soft">Each role has one job and few tools. They share one list of evidence, and one of them is there to disagree.</p>
        <TeamFlow />
      </section>
      <section aria-labelledby="crash">
        <h2 id="crash" className="text-4xl sm:text-5xl">What if the server dies during a fix?</h2>
        <p className="mt-4 max-w-3xl text-xl text-soft">An automatic test does exactly this with a real process. The shop records one fix before the crash and still one fix after the recovery.</p>
        <ol className="mt-8 grid gap-x-8 gap-y-6 sm:grid-cols-2 lg:grid-cols-4">
          {CRASH.map(([name, text], i) => <li key={name} className={`border-t-4 pt-4 ${i === 1 ? "border-bad" : "border-good"}`}><h3 className="font-sans text-xl leading-tight font-bold">{name}</h3><p className="mt-1.5 text-base text-soft">{text}</p></li>)}
        </ol>
        <p className="mt-6 text-base text-soft">Test: <code className="font-mono text-sm">backend/tests/test_durability.py</code></p>
      </section>
      <section aria-labelledby="promises" className="band slab weave py-16">
        <h2 id="promises" className="text-4xl sm:text-5xl">What must never go wrong</h2>
        <dl className="mt-8 grid gap-x-14 gap-y-9 md:grid-cols-2">
          {PROMISES.map(([name, text]) => <div key={name}><dt className="font-paint text-3xl leading-tight">{name}</dt><dd className="mt-1.5 max-w-prose text-soft">{text}</dd></div>)}
        </dl>
      </section>
      <section aria-labelledby="limits" className="max-w-3xl">
        <h2 id="limits" className="text-4xl">What it is not</h2>
        <p className="mt-4 text-soft">The shop is a simulation with virtual time, not a production system. Its repairs only ever touch this shop. On a <Link className="link" href="/real-app">real app</Link> it can read and advise, not change. The rules engine makes the same choices without AI, so the site works when free model quota is finished. Every run says which one made the decisions.</p>
        <p className="mt-6"><Link className="button button-main inline-flex items-center" href="/evals">See how often it is right</Link></p>
      </section>
    </div>
  );
}
