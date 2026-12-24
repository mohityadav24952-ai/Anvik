"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useRef } from "react";

/** All pages behind one button on a phone. It closes after a choice. */
export function PhoneMenu({ links }: { links: [string, string][] }) {
  const path = usePathname();
  const box = useRef<HTMLDetailsElement>(null);
  return (
    <details ref={box} className="group lg:hidden" onKeyDown={(e) => { if (e.key === "Escape") box.current!.open = false; }}>
      <summary className="flex min-h-12 list-none items-center gap-2 px-3 outline-white [&::-webkit-details-marker]:hidden">
        <svg aria-hidden viewBox="0 0 24 24" className="size-6 fill-none stroke-current stroke-2 [stroke-linecap:round]"><path className="group-open:hidden" d="M4 7h16M4 12h16M4 17h16" /><path className="hidden group-open:block" d="M6 6l12 12M18 6 6 18" /></svg>Menu
      </summary>
      <ul className="absolute inset-x-0 top-full border-b border-[#c99a50] bg-brand px-4 pb-3 shadow-xl">
        {links.map(([href, name]) => (
          <li key={href} className="border-t border-white/15"><Link href={href} aria-current={path === href ? "page" : undefined} onClick={() => { box.current!.open = false; }} className="flex min-h-13 items-center text-lg outline-white aria-[current]:text-[#ecc27a]">{name}</Link></li>
        ))}
      </ul>
    </details>
  );
}
