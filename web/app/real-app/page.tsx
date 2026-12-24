import type { Metadata } from "next";
import { RealApp } from "@/components/RealApp";
import { MARGDARSHAK_REPO, MARGDARSHAK_URL } from "@/lib/config";

export const metadata: Metadata = { title: "Try on a real app" };

const FACTS = [
  ["Target", "MargDarshak, a live travel planner built with Next.js and FastAPI"],
  ["What Nidanix checks", "Health pages, public commits and the last deploy"],
  ["Safety boundary", "Strictly read-only. It gives advice and writes nothing"],
] as const;

const CHECK = [
  ["Is it up?", "Nidanix opens the app's health pages."],
  ["What fails?", "It reads the server log, with personal details hidden first."],
  ["What changed?", "It compares the error with recent public commits."],
  ["You decide", "It names a likely cause. It has no tool to change anything."],
] as const;

export default function RealAppPage() {
  return (
    <>
      <header className="grid items-center gap-x-14 gap-y-12 py-12 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.15fr)] lg:py-16">
        <div>
          <p className="text-lg font-semibold text-accent">Real-world read-only target</p>
          <h1 className="mt-2 text-4xl sm:text-6xl">Testing Nidanix on a live app</h1>
          <dl className="mt-6">
            {FACTS.map(([name, text]) => <div key={name} className="border-t border-line py-3"><dt className="font-bold">{name}</dt><dd className="text-soft">{text}</dd></div>)}
          </dl>
          <div className="mt-5 flex flex-wrap items-center gap-x-5 gap-y-3">
            <a className="button button-main inline-flex items-center" href="#check">Jump to read-only check</a>
            <a className="link" href={MARGDARSHAK_URL} target="_blank" rel="noopener noreferrer">Open live app<span className="sr-only"> (new tab)</span></a>
            <a className="link" href={MARGDARSHAK_REPO} target="_blank" rel="noopener noreferrer">Source code</a>
          </div>
        </div>
        <figure className="photo relative">
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img className="h-auto w-full rounded-xs" src="/target-app.webp" width={1200} height={750} alt="The home page of the target app: a lit map of India and a form for planning a journey" />
          <figcaption className="target-badge">Target app, read-only</figcaption>
        </figure>
      </header>

      <section id="check" aria-labelledby="check-title" className="depot full-bleed -mb-20">
        <div className="mx-auto grid max-w-7xl gap-10 px-4 py-14 sm:px-6">
          <div>
            <h2 id="check-title" className="text-4xl sm:text-5xl">We try Nidanix on it, read-only</h2>
            <p className="mt-3 max-w-3xl text-xl leading-snug text-soft">The bazaar is a simulation, and this app is not. Here the agent may look and advise, and a person makes every fix.</p>
          </div>
          <ol className="route grid gap-x-8 gap-y-7 md:grid-cols-4">
            {CHECK.map(([name, text]) => <li key={name} className="relative"><h3 className="text-2xl">{name}</h3><p className="mt-1 text-soft">{text}</p></li>)}
          </ol>
          <RealApp />
        </div>
      </section>
    </>
  );
}
