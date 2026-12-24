/** Line icons on a 24 by 24 grid. They decorate text and are never the only label. */
export const PATHS = {
  boxes: "M4 12h8v8H4zM12 12h8v8h-8zM8 4h8v8H8z",
  eye: "M2 12s4-7 10-7 10 7 10 7-4 7-10 7S2 12 2 12zM12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6z",
  pulse: "M2 12h4l3-8 5 16 3-8h5",
  branch: "M6 4v16M6 15c8 0 12-3 12-9M18 6a2 2 0 1 0 0-4 2 2 0 0 0 0 4z",
  data: "M4 6c0-4 16-4 16 0v12c0 4-16 4-16 0zM4 6c0 4 16 4 16 0M4 12c0 4 16 4 16 0",
  search: "M11 18a7 7 0 1 0 0-14 7 7 0 0 0 0 14zM16 16l5 5",
  scale: "M12 3v18M7 21h10M4 7h16M4 7l-2 7h5zM20 7l-3 7h5z",
  wrench: "M14 7a5 5 0 0 1 6-4l-3 3 1 2 2 1 3-3a5 5 0 0 1-7 6L7 21l-4-4 9-9z",
  hand: "M5 12V8a1.5 1.5 0 0 1 3 0V5a1.5 1.5 0 0 1 3 0V4a1.5 1.5 0 0 1 3 0v2a1.5 1.5 0 0 1 3 0v9c0 4-3 7-6 7-4 0-5-3-6-5z",
  check: "M4 13l5 5L20 6",
  undo: "M8 4L3 9l5 5M3 9h11a6 6 0 0 1 0 12h-3",
  book: "M4 4h7a2 2 0 0 1 2 2v14a2 2 0 0 0-2-2H4zM20 4h-5a2 2 0 0 0-2 2v14a2 2 0 0 1 2-2h5z",
  team: "M8 11a3 3 0 1 0 0-6 3 3 0 0 0 0 6zM2 20c0-8 12-8 12 0M16 11a3 3 0 1 0-1-5.8M17 14c3 0 5 2 5 6",
  bell: "M6 17V11a6 6 0 0 1 12 0v6l2 2H4zM10 22h4",
  shield: "M12 3l8 3v6c0 5-3 8-8 10-5-2-8-5-8-10V6z",
} as const;

export type IconName = keyof typeof PATHS;

export function Icon({ name, className = "size-5" }: { name: IconName; className?: string }) {
  return (
    <svg aria-hidden viewBox="0 0 24 24" className={`shrink-0 fill-none stroke-current ${className}`} strokeWidth={1.8} strokeLinecap="round" strokeLinejoin="round">
      <path d={PATHS[name]} />
    </svg>
  );
}
