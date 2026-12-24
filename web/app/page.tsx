import { CaseFile } from "@/components/CaseFile";
import { Hero } from "@/components/Hero";
import { History } from "@/components/History";
import { ReplayRow } from "@/components/ReplayRow";
import { Stall } from "@/components/Shop";
import { StartRun } from "@/components/StartRun";
import { buildClues } from "@/lib/clues";
import { getReplay, getReplays } from "@/lib/data";
import { buildStory } from "@/lib/story";

/** The recording behind the first screen: the storefront fails, but the cause is somewhere else. */
const STORY = "bug-coupon";

const PARTS: [string, string][] = [
  ["LangGraph", "Runs the team of agents, waits for a human, and continues from the last saved step."],
  ["MCP", "Two tool servers. One can only read. The other can write, and it checks the approval itself."],
  ["FastAPI and PostgreSQL", "Queue, leases and one-time keys. If the server dies during a fix, the fix is still applied once."],
  ["RAG", "Finds the right runbook. It is advice for the agent and never counts as evidence."],
  ["Next.js", "Plays live runs and recordings on the same screen. Recordings need no server and no AI quota."],
  ["Evals", "26 known faults, 10 harder ones and 24 planted attacks, all scored by code."],
];

export default async function Home() {
  const cards = await getReplays();
  const replays = await Promise.all(cards.map(async (card) => ({ card, replay: await getReplay(card.id) })));
  const told = replays.find(({ card }) => card.id === STORY)?.replay;
  const story = told && buildStory(STORY, told);
  const clues = told && buildClues(STORY, told);
  return (
    <>
      {story ? <Hero story={story} /> : <div id="start" className="mx-auto max-w-xl pt-10"><h1 className="mb-6 text-5xl">An agent that finds the cause and proves the fix</h1><StartRun /></div>}
      {clues && <CaseFile clues={clues} />}

      <section className="band mt-14 py-16 [--band:var(--color-inset)]" aria-labelledby="recordings">
        <h2 id="recordings" className="text-4xl sm:text-6xl">More recorded runs</h2>
        <p className="mt-4 max-w-2xl text-xl text-soft">Play them step by step, including one that the agent could not solve. Each bar is one minute.</p>
        <ul className="mt-9 grid gap-5 lg:grid-cols-2">
          {replays.map(({ card, replay }) => replay && <ReplayRow key={card.id} card={card} replay={replay} />)}
        </ul>
      </section>

      <section className="pt-20" aria-labelledby="parts">
        <h2 id="parts" className="text-4xl sm:text-6xl">How it is built</h2>
        <ul className="mt-10 grid gap-x-3 gap-y-8 sm:grid-cols-2 lg:grid-cols-3">
          {PARTS.map(([name, job], i) => <Stall key={name} name={name} index={i}>{job}</Stall>)}
        </ul>
      </section>

      <History />
    </>
  );
}
