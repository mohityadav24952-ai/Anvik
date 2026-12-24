import Link from "next/link";
import { CaseFile } from "@/components/CaseFile";
import { Hero } from "@/components/Hero";
import { History } from "@/components/History";
import { ReplayRow } from "@/components/ReplayRow";
import { StartRun } from "@/components/StartRun";
import { Architecture } from "@/components/Workflow";
import { buildClues } from "@/lib/clues";
import { getReplay, getReplays } from "@/lib/data";
import { buildStory } from "@/lib/story";

/** The recording behind the first screen: the storefront fails, but the cause is somewhere else. */
const STORY = "bug-coupon";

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
        <h2 id="recordings" className="text-4xl sm:text-5xl">Recorded investigations</h2>
        <p className="mt-4 max-w-2xl text-xl text-soft">Five different cases, each with its real ending. One of them the agent could not solve.</p>
        <ul className="mt-9 grid gap-5 lg:grid-cols-2">
          {replays.map(({ card, replay }) => replay && <ReplayRow key={card.id} card={card} replay={replay} />)}
        </ul>
        <History />
      </section>

      <section className="pt-20" aria-labelledby="parts">
        <h2 id="parts" className="text-4xl sm:text-5xl">How it is built</h2>
        <p className="mt-4 max-w-2xl text-xl text-soft">Agents may think freely. Changing something is a different matter.</p>
        <Architecture />
        <p className="mt-6"><Link className="button inline-flex items-center" href="/how-it-works">See how the agents work together</Link></p>
      </section>
    </>
  );
}
