import type { ReactNode } from "react";

/** Day paint, darkened by the night theme. */
const shade = (paint: string) => `color-mix(in oklab, ${paint}, var(--dusk) var(--dim))`;
const AWNING = ["#8c2450", "#1f6b52", "#cf9434", "#651537"];

/** A stall: the name is on the board, the job is on the counter. */
export function Stall({ name, index, as: Tag = "li", children }: { name: string; index: number; as?: "li" | "div"; children: ReactNode }) {
  const paint = AWNING[index % AWNING.length]!;
  return (
    <Tag className="stall flex flex-col">
      <h3 className="stall-sign mx-3 px-4 pt-3.5 pb-3 text-center text-2xl">{name}</h3>
      <svg aria-hidden viewBox="0 0 240 40" preserveAspectRatio="none" className="stall-awning relative z-10 block h-11 w-full">
        <defs><linearGradient id="fold" x2="0" y2="1"><stop stopColor="#fff" stopOpacity={0.28} /><stop offset={0.3} stopColor="#fff" stopOpacity={0} /><stop offset={0.72} stopColor="#000" stopOpacity={0.12} /><stop offset={1} stopColor="#000" stopOpacity={0.5} /></linearGradient></defs>
        {Array.from({ length: 10 }, (_, i) => {
          const cloth = `M${8 + i * 22.4} 0h22.4L${(i + 1) * 24} 29a12 9 0 0 1-24 0z`;
          return <g key={i}><path d={cloth} fill={shade(i % 2 ? "#f6e6d4" : paint)} /><path d={cloth} fill="url(#fold)" /></g>;
        })}
      </svg>
      <p className="panel stall-counter mx-3 -mt-5 grow rounded-t-none border-t-0 px-5 pt-10 pb-6">{children}</p>
    </Tag>
  );
}

/** The top of an inner page. */
export function PageHead({ title, board = false, children }: { title: string; board?: boolean; children: ReactNode }) {
  return (
    <header className={`band slab page-head ${board ? "page-head-board" : ""} flex min-h-[25rem] flex-col justify-end pt-14 pb-12`}>
      <h1 className="max-w-4xl text-4xl sm:text-6xl">{title}</h1>
      <p className="mt-5 max-w-2xl text-xl leading-snug sm:text-2xl sm:leading-snug">{children}</p>
    </header>
  );
}
