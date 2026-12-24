import type { Metadata } from "next";
import { Atlas } from "@/components/Atlas";
import { RealApp } from "@/components/RealApp";

export const metadata: Metadata = { title: "MargDarshak, live app" };

const READS = [
  ["Is it up?", "The app's own health pages."],
  ["What fails?", "Its server log. Names, emails, phone numbers and keys are hidden before anything else sees the text."],
  ["What changed?", "Public commits and deploys. Files named in an error are compared with files changed in each commit."],
  ["You decide", "The agent names a likely cause and a commit. It has no tool that could change anything here."],
] as const;

/** This page has its own look on purpose: MargDarshak is another project, and Nidanix is only a visitor in it. */
export default function RealAppPage() {
  return (
    <div className="atlas full-bleed -mb-20 pb-24">
      <div className="mx-auto grid max-w-7xl gap-14 px-4 pt-10 sm:px-6">
        <header className="grid items-center gap-8 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.15fr)]">
          <div>
            <p className="inline-block rounded-full border-2 border-accent px-4 py-0.5 font-semibold">A separate project, live on the internet</p>
            <h1 className="mt-5 text-5xl sm:text-7xl">MargDarshak</h1>
            <p className="mt-4 max-w-xl text-xl leading-snug">A travel planner that people can really use. It is not part of the shop. Nidanix visits it to read its health, errors and code changes, and then only gives advice.</p>
          </div>
          <div className="sheet overflow-hidden p-2"><Atlas /></div>
        </header>
        <RealApp />
        <section aria-labelledby="reads">
          <h2 id="reads" className="text-4xl">The route of one check</h2>
          <ol className="route mt-7 grid gap-x-8 gap-y-7 md:grid-cols-4">
            {READS.map(([name, text]) => <li key={name} className="relative"><h3 className="text-2xl">{name}</h3><p className="mt-1.5 text-soft">{text}</p></li>)}
          </ol>
        </section>
      </div>
    </div>
  );
}
