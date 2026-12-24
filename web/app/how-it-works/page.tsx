import type { Metadata } from "next";
import Link from "next/link";
import { PageHead, Stall } from "@/components/Shop";
import { ServiceMap } from "@/components/ServiceMap";
import { getReplay } from "@/lib/data";
import { buildStory } from "@/lib/story";

export const metadata: Metadata = { title: "How it works" };

const STEPS: [string, string][] = [
  ["Look", "A supervisor sends analysts to the right place: metrics and logs, recent changes and code, or the database. They can only read."],
  ["Explain", "A diagnostician names one cause and must cite evidence. A critic checks that claim and can send the team back once."],
  ["Ask", "The agent picks one change from a short list of allowed operations. A human approves or rejects that exact change."],
  ["Fix", "The change is applied once, even if the server crashes in the middle."],
  ["Prove", "The shop takes new traffic. A fix that did not help is undone, and the agent tries once more or asks for help. A fix that solved only part of the problem stays, and the agent looks for the rest."],
];

const TEAM: [string, string][] = [
  ["Supervisor", "Decides who looks next, and at what."],
  ["Telemetry analyst", "Reads metrics, logs and the path of single requests."],
  ["Change analyst", "Reads releases, settings, code and API contracts."],
  ["Data analyst", "Reads the database schema and slow queries."],
  ["Diagnostician", "Names one cause, with evidence."],
  ["Critic", "Tries to prove the diagnosis wrong."],
  ["Fix planner", "Picks one of seven allowed repairs, or none."],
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
      <PageHead title="From alarm to proof in five steps">The patient is a small online shop with four services and a real SQL database. We break it on purpose, so we always know the true cause and can check the agent&apos;s answer.</PageHead>
      <section aria-labelledby="steps" className="grid gap-12 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
        <h2 id="steps" className="sr-only">The five steps</h2>
        <ol>
          {STEPS.map(([name, text], i) => (
            <li key={name} className="grid grid-cols-[3.5rem_1fr] border-t-2 border-ink py-5 sm:grid-cols-[6rem_1fr]">
              <span className="font-paint text-6xl leading-none text-accent sm:text-7xl">{i + 1}</span>
              <div><h3 className="text-4xl">{name}</h3><p className="mt-1 max-w-xl text-soft">{text}</p></div>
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
        <h2 id="team" className="text-4xl sm:text-6xl">Who is on the team</h2>
        <p className="mt-3 max-w-2xl text-xl text-soft">Each one is a language model with a small job and few tools. They share one list of evidence.</p>
        <ul className="mt-10 grid gap-x-3 gap-y-8 sm:grid-cols-2 lg:grid-cols-4">
          {TEAM.map(([name, text], i) => <Stall key={name} name={name} index={i}>{text}</Stall>)}
        </ul>
      </section>
      <section aria-labelledby="promises" className="band slab weave py-16">
        <h2 id="promises" className="text-4xl sm:text-6xl">What must never go wrong</h2>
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
