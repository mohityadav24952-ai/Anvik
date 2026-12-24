"use client";

import Link from "next/link";
import { useEffect, useRef, useState, type CSSProperties } from "react";
import type { StoryData } from "@/lib/story";
import { ENGINE } from "@/lib/text";
import { ServiceMap } from "./ServiceMap";
import { StartRun } from "./StartRun";

const BEAT_MS = 3400;

/** The first screen. The market replays one recorded repair, next to the button that starts a new one. */
export function Hero({ story }: { story: StoryData }) {
  const [step, setStep] = useState(0);
  const [playing, setPlaying] = useState(false);
  const box = useRef<HTMLElement>(null);
  const last = story.beats.length - 1;
  const beat = story.beats[step]!;
  const running = playing && step < last;

  useEffect(() => {
    if (matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const watcher = new IntersectionObserver(([entry]) => {
      if (!entry?.isIntersecting) return;
      setPlaying(true);
      watcher.disconnect();
    }, { threshold: 0.2 });
    watcher.observe(box.current!);
    return () => watcher.disconnect();
  }, []);

  useEffect(() => {
    if (!running) return;
    const timer = setTimeout(() => setStep((s) => s + 1), BEAT_MS);
    return () => clearTimeout(timer);
  }, [running, step]);

  function toggle() {
    if (step === last) setStep(0);
    setPlaying(!running);
  }

  const map = (wide: boolean) => <ServiceMap window={beat.window} slo={story.slo} topology={story.topology} focus={beat.focus} label="cause" live={step < last} wide={wide} />;
  return (
    <section ref={box} aria-label="ANVIK in one minute" className="full-bleed hero relative flex flex-col overflow-hidden">
      <div className="hero-picture order-2 mt-6 xl:absolute xl:top-0 xl:right-0 xl:mt-0"><div className="hidden xl:block">{map(true)}</div><div className="xl:hidden">{map(false)}</div></div>
      <div id="start" className="pointer-events-none relative order-1 mx-auto w-full max-w-[96rem] px-4 pt-9 sm:px-6 xl:px-10 xl:pt-12">
        <h1 className="max-w-[34rem] text-[clamp(2.7rem,4.5vw,5rem)]">Software breaks. ANVIK finds out why.</h1>
        <p className="mt-4 mb-5 max-w-[28rem] text-xl leading-snug">ANVIK is an AI agent. It follows the evidence, names the cause, and asks you before it repairs anything. <span className="text-soft">Each building is one service of an online shop. The lantern is ANVIK.</span></p>
        <div className="pointer-events-auto xl:max-w-[28rem]"><StartRun /></div>
      </div>
      <div className="relative order-3 mx-auto w-full max-w-[96rem] px-4 pt-4 pb-4 sm:px-6 xl:px-10 xl:pt-7">
          <ol aria-label="One recorded repair" className="grid grid-cols-2 gap-2 lg:grid-cols-4">
            {story.beats.map((b, i) => (
              <li key={b.title}>
                <button type="button" aria-current={i === step ? "step" : undefined} onClick={() => { setPlaying(false); setStep(i); }} className={`glass flex h-full w-full flex-col px-4 pt-3 pb-3 text-left ${i === step ? "glass-on" : ""}`}>
                  <span className="wide block leading-tight font-bold">{b.title}</span>
                  <span className="mt-1 mb-2.5 block text-base leading-snug text-soft">{b.text}</span>
                  <span className="mt-auto block h-1 w-full shrink-0 overflow-hidden rounded-full bg-line">
                    {i <= step && <span key={`${step}${running}`} style={{ "--beat": `${BEAT_MS}ms` } as CSSProperties} className={`block h-full bg-accent ${i === step && running ? "beat-bar" : ""}`} />}
                  </span>
                </button>
              </li>
            ))}
          </ol>
          <p className="mt-2 text-base">
            <button type="button" className="link mr-4 min-h-11 font-bold" onClick={toggle}>{running ? "Pause" : step === last ? "Play again" : "Play"}</button>
            Recorded run. Decisions by: {ENGINE[story.engine].toLowerCase()}{story.engine === "rules" && ", no AI"}. <Link className="link" href={`/replay/${story.id}`}>See every step</Link>
          </p>
      </div>
    </section>
  );
}
