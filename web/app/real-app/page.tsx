/* eslint-disable @next/next/no-img-element */
import type { Metadata } from "next";
import { Fraunces } from "next/font/google";
import { RealApp } from "@/components/RealApp";
import { MARGDARSHAK_REPO, MARGDARSHAK_URL } from "@/lib/config";

/* MargDarshak's own headline typeface. Only this page loads it. */
const fraunces = Fraunces({ subsets: ["latin"], weight: "variable", variable: "--font-fraunces" });

export const metadata: Metadata = { title: "MargDarshak, live app" };

const DOES = ["Joins trains, flights, buses and hotel stays into one trip", "Compares routes by price, time and departure", "Says where every price and time came from"];

const CHECK = [
  ["Is it up?", "Nidanix opens the app's health pages."],
  ["What fails?", "It reads the server log, with personal details hidden first."],
  ["What changed?", "It compares the error with recent public commits."],
  ["You decide", "It names a likely cause. It has no tool to change anything."],
] as const;

/** This page has its own look on purpose: MargDarshak is another project, and Nidanix is only a visitor in it. */
export default function RealAppPage() {
  return (
    <div className={`${fraunces.variable} journal full-bleed -mb-20`}>
      <header className="mx-auto grid max-w-7xl items-center gap-x-14 gap-y-12 px-4 py-12 sm:px-6 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.2fr)] lg:py-14">
        <div>
          <p className="text-lg font-semibold">My other project, live on the internet</p>
          <h1 className="mt-2 text-5xl xl:text-6xl">MargDarshak plans trips across India</h1>
          <ul className="mt-5 grid gap-2 text-xl leading-snug">
            {DOES.map((text) => <li key={text} className="does">{text}</li>)}
          </ul>
          <div className="mt-7 flex flex-wrap items-center gap-x-6 gap-y-3">
            <a className="button button-main ticket" href={MARGDARSHAK_URL} target="_blank" rel="noopener noreferrer">Open the live app<span className="sr-only"> (new tab)</span></a>
            <a className="link font-semibold" href={MARGDARSHAK_REPO} target="_blank" rel="noopener noreferrer">Source code</a>
          </div>
        </div>
        <figure>
          <div className="collage">
            <img className="collage-ghat" src="/margdarshak/varanasi.webp" width={960} height={753} alt="Ahilya Ghat in Varanasi at golden hour" />
            <img className="collage-home" src="/margdarshak/home.webp" width={1200} height={750} alt="The home page of MargDarshak: a lit map of India and a journey form" />
            <img className="collage-map" src="/margdarshak/route-map.webp" width={440} height={536} alt="A route from Dehradun to Bengaluru on the map of the app" />
          </div>
          <figcaption className="mt-3 text-base text-soft">Two real screens of the app. Photo: <a className="link" href="https://commons.wikimedia.org/wiki/File:Ahilya_Ghat_by_the_Ganges,_Varanasi.jpg" target="_blank" rel="noopener noreferrer">Ken Wieland</a>, <a className="link" href="https://creativecommons.org/licenses/by-sa/2.0/" target="_blank" rel="noopener noreferrer">CC BY-SA 2.0</a>, cropped and toned.</figcaption>
        </figure>
      </header>

      <section aria-labelledby="visitor" className="depot">
        <div className="mx-auto grid max-w-7xl gap-10 px-4 py-14 sm:px-6">
          <div>
            <h2 id="visitor" className="text-4xl sm:text-5xl">We try Nidanix on it, read-only</h2>
            <p className="mt-3 max-w-3xl text-xl leading-snug text-soft">The bazaar is a simulation, and MargDarshak is not. Here the agent may look and advise, and a person makes every fix.</p>
          </div>
          <ol className="route grid gap-x-8 gap-y-7 md:grid-cols-4">
            {CHECK.map(([name, text]) => <li key={name} className="relative"><h3 className="text-2xl">{name}</h3><p className="mt-1 text-soft">{text}</p></li>)}
          </ol>
          <RealApp />
        </div>
      </section>
    </div>
  );
}
