import type { Metadata } from "next";
import { Anek_Devanagari, Anek_Latin, Rozha_One } from "next/font/google";
import Link from "next/link";
import type { ReactNode } from "react";
import { NAME, REPO_URL } from "@/lib/config";
import { PhoneMenu } from "@/components/PhoneMenu";
import { THEME_SCRIPT, ThemeSwitch } from "@/components/ThemeSwitch";
import "./globals.css";

/* Rozha One has the weight of a painted shop sign. Anek is the quiet voice for everything else. */
const display = Rozha_One({ subsets: ["latin"], weight: "400", variable: "--font-display" });
const hindi = Anek_Devanagari({ subsets: ["devanagari"], weight: "700", variable: "--font-hindi", preload: false });
const body = Anek_Latin({ subsets: ["latin"], axes: ["wdth"], variable: "--font-body" });

const PAGES: [string, string][] = [["/how-it-works", "How it works"], ["/#recordings", "Investigations"], ["/evals", "Test results"]];

export const metadata: Metadata = {
  title: { default: `${NAME}: an AI agent that repairs a broken shop`, template: `%s | ${NAME}` },
  description: "Watch an AI agent find why a service broke, ask a human before fixing it, and prove that it recovered.",
};

export default function Layout({ children }: { children: ReactNode }) {
  return (
    <html lang="en" className={`${hindi.variable} ${body.variable} ${display.variable}`} suppressHydrationWarning>
      <head><script dangerouslySetInnerHTML={{ __html: THEME_SCRIPT }} /></head>
      <body>
        <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:z-30 focus:bg-panel focus:p-3">Skip to content</a>
        <header className="sticky top-0 z-20">
          <div className="top-bar text-white">
            <div className="mx-auto flex max-w-7xl items-center px-4 sm:px-6">
              <Link href="/" className="mr-auto flex items-baseline gap-3 wide py-2.5 font-paint text-2xl outline-white sm:text-3xl">{NAME}<span lang="hi" className="hidden text-xl text-[#ecc27a] sm:inline sm:text-2xl">निदान</span></Link>
              <nav aria-label="Main" className="flex text-base font-semibold whitespace-nowrap sm:[font-stretch:116%]">
                <PhoneMenu links={[...PAGES, ["/real-app", "Other project: MargDarshak"]]} />
                {PAGES.map(([href, name]) => <Link key={href} className="hidden px-4 py-3 outline-white hover:underline hover:underline-offset-8 lg:block" href={href}>{name}</Link>)}
                {REPO_URL && <a className="hidden px-4 py-3 outline-white hover:underline hover:underline-offset-8 lg:block" href={REPO_URL}>Source code</a>}
                <Link className="my-2 ml-3 hidden items-center gap-2 rounded-full border border-[#8fc3a4] bg-[#173c2f] px-4 text-[#e4f3e6] outline-white hover:bg-[#23543f] lg:flex" href="/real-app"><span aria-hidden className="size-2 rounded-full bg-[#8fdcae]" />Other project: MargDarshak</Link>
                <ThemeSwitch />
              </nav>
            </div>
          </div>
        </header>
        <main id="main" className="mx-auto max-w-7xl px-4 pb-20 sm:px-6">{children}</main>
        <footer className="foot text-white">
          <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-x-10 gap-y-3 px-4 py-8 sm:px-6">
            <p className="max-w-xl">{NAME} comes from the Hindi word <span lang="hi">निदान</span> (nidan), diagnosis. The shop is a simulation, built to be broken.</p>
            <p><Link className="underline underline-offset-4 outline-white" href="/real-app">Other project: MargDarshak</Link></p>
            <p>Built by Mohit Kumar Yadav{REPO_URL && <>. <a className="underline underline-offset-4 outline-white" href={REPO_URL}>Source code</a></>}</p>
          </div>
        </footer>
      </body>
    </html>
  );
}
