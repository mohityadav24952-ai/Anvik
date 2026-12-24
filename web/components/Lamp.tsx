type Tone = "good" | "bad" | "wait";

const COLOR: Record<Tone, string> = { good: "bg-good", bad: "bg-bad", wait: "bg-wait" };
const SHAPE: Record<Tone, string> = { good: "rounded-full", bad: "rounded-none", wait: "rotate-45 rounded-none scale-90" };

/** A status mark. Each state has its own shape, so it never depends on colour alone. */
export function Lamp({ tone, live = false }: { tone: Tone; live?: boolean }) {
  return <span aria-hidden className={`inline-block size-3 shrink-0 ${COLOR[tone]} ${SHAPE[tone]} ${live ? "lamp-live" : ""}`} />;
}
