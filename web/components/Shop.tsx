import type { ReactNode } from "react";

/** The top of an inner page. */
export function PageHead({ title, board = false, children }: { title: string; board?: boolean; children: ReactNode }) {
  return (
    <header className={`band slab page-head ${board ? "page-head-board" : ""} flex min-h-[25rem] flex-col justify-end pt-14 pb-12`}>
      <h1 className="max-w-4xl text-4xl sm:text-6xl">{title}</h1>
      <p className="mt-5 max-w-2xl text-xl leading-snug sm:text-2xl sm:leading-snug">{children}</p>
    </header>
  );
}
