import type { Metadata } from "next";
import { Fraunces } from "next/font/google";
import { BrowserFrame } from "@/components/BrowserFrame";
import { RealApp } from "@/components/RealApp";
import { Travels } from "@/components/Travels";
import { MARGDARSHAK_REPO, MARGDARSHAK_URL } from "@/lib/config";

/* MargDarshak's own headline typeface. Only this page loads it. */
const fraunces = Fraunces({ subsets: ["latin"], weight: "variable", variable: "--font-fraunces" });

export const metadata: Metadata = { title: "MargDarshak, live app" };

const READS = [
  ["Is it up?", "The app's own health pages."],
  ["What fails?", "Its server log. Names, emails, phone numbers and keys are hidden before anything else sees the text."],
  ["What changed?", "Public commits and deploys. Files named in an error are compared with files changed in each commit."],
  ["You decide", "The agent names a likely cause and a commit. It has no tool that could change anything here."],
] as const;

const SOURCES: [string, string, boolean][] = [
  ["Health pages", "Working", true],
  ["Public commits and deploys", "Working", true],
  ["Real server log", "Built, but no real log has been read yet", false],
];

/** This page has its own look on purpose: MargDarshak is another project, and Nidanix is only a visitor in it. */
export default function RealAppPage() {
  return (
    <div className={`${fraunces.variable} journal full-bleed -mb-20`}>
      <header className="ghat">
        <picture>
          <source media="(width < 48rem)" srcSet="/margdarshak/varanasi-960.webp" />
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img className="ghat-photo" src="/margdarshak/varanasi.webp" width={1920} height={1320} fetchPriority="high" alt="Ahilya Ghat in Varanasi at golden hour, with boats on the Ganga" />
        </picture>
        <div className="ghat-text">
          <p className="text-lg font-semibold">MargDarshak, my other project</p>
          <h1 className="mt-3 text-5xl lg:text-6xl xl:text-7xl">All of India, planned as one journey</h1>
          <p className="mt-5 max-w-lg text-xl leading-snug">A travel planner that joins trains, flights, buses and hotel stays into one trip, and says where every price and time came from.</p>
          <div className="mt-7 flex flex-wrap items-center gap-x-6 gap-y-3">
            <a className="button button-main ticket" href={MARGDARSHAK_URL} target="_blank" rel="noopener noreferrer">Open the live app<span className="sr-only"> (new tab)</span></a>
            <a className="link font-semibold" href="#journey">See how it plans a trip</a>
          </div>
        </div>
      </header>

      <div className="mx-auto max-w-7xl px-4 sm:px-6">
        <BrowserFrame />
        <p className="mt-4 flex flex-wrap justify-between gap-x-8 gap-y-1 text-base text-soft">
          <span>Real screens of the live site, taken on 24 December 2026.</span>
          <span>Top photo: Ahilya Ghat, Varanasi, by <a className="link" href="https://commons.wikimedia.org/wiki/File:Ahilya_Ghat_by_the_Ganges,_Varanasi.jpg" target="_blank" rel="noopener noreferrer">Ken Wieland</a>, <a className="link" href="https://creativecommons.org/licenses/by-sa/2.0/" target="_blank" rel="noopener noreferrer">CC BY-SA 2.0</a>, cropped and toned.</span>
        </p>
      </div>

      <Travels />

      <section aria-labelledby="visitor" className="depot">
        <div className="mx-auto grid max-w-7xl gap-14 px-4 py-20 sm:px-6 lg:py-28">
          <div className="grid gap-x-16 gap-y-8 lg:grid-cols-2">
            <div>
              <h2 id="visitor" className="text-4xl sm:text-6xl">Nidanix can check this real app too</h2>
              <p className="mt-5 max-w-xl text-xl leading-snug">MargDarshak runs on the internet on its own. Nidanix may only read there. It reports what it finds and changes nothing.</p>
            </div>
            <dl className="self-end" aria-label="What it can read today">
              {SOURCES.map(([name, state, works]) => <div key={name} className="flex flex-wrap justify-between gap-x-6 border-t border-line py-3.5 text-lg"><dt className="font-semibold">{name}</dt><dd className={works ? "text-good" : "text-soft"}>{state}</dd></div>)}
            </dl>
          </div>
          <RealApp />
          <section aria-labelledby="reads">
            <h3 id="reads" className="text-3xl sm:text-4xl">What happens in one check</h3>
            <ol className="route mt-8 grid gap-x-8 gap-y-7 md:grid-cols-4">
              {READS.map(([name, text]) => <li key={name} className="relative"><h4 className="text-2xl">{name}</h4><p className="mt-1.5 text-soft">{text}</p></li>)}
            </ol>
          </section>
          <p className="text-soft">MargDarshak has its own <a className="link text-ink" href={MARGDARSHAK_REPO} target="_blank" rel="noopener noreferrer">source code on GitHub</a>.</p>
        </div>
      </section>
    </div>
  );
}
