import type { CSSProperties } from "react";
import type { Health, MetricWindow, Service } from "@/lib/types";
import { SERVICE_JOB, percent } from "@/lib/text";

interface Props {
  window: MetricWindow;
  slo: Health["slo"];
  topology: Record<Service, string[]>;
  focus: Service | null;
  /** How many pieces of evidence were read about each service. */
  clues?: Partial<Record<Service, number>>;
  /** Shown next to the lantern. */
  label?: string;
  /** Moves the traffic along the roads. */
  live?: boolean;
  /** The whole picture, with the empty part on the left that holds a headline. */
  wide?: boolean;
  /** Only names and a red or green dot, without outside companies. For a small map next to text. */
  quiet?: boolean;
}

type Point = readonly [number, number];
type Box = readonly [number, number, number, number];
const [WIDTH, HEIGHT] = [1672, 941];
/** Without the empty left part. */
const LEFT = 520;

/** All places are pixels of the picture, so roads, boards and lantern always sit on the painted street.
    `cut` is the part of the picture with this shop closed: left, top, width, height. */
const PLAN: Record<Service, { cut: Box; board: Point; lantern: Point }> = {
  pricing: { cut: [766, 0, 418, 384], board: [1100, 74], lantern: [893, 326] },
  orders: { cut: [446, 26, 483, 638], board: [692, 66], lantern: [655, 500] },
  inventory: { cut: [1086, 76, 586, 528], board: [1430, 128], lantern: [1545, 545] },
  storefront: { cut: [756, 266, 916, 675], board: [1112, 392], lantern: [880, 800] },
};
/** Services of other companies have no shop here, only a sign at the edge of the town. */
const OUTSIDE: Record<string, Point> = { "paygate (external)": [636, 660], "fx-rates (external)": [1322, 46] };
const ROADS: Record<string, string> = {
  "storefront>orders": "M1020 778L842 690Q800 668 800 630L792 462",
  "storefront>pricing": "M1020 778L862 700Q836 676 852 630L893 500Q915 440 950 318",
  "storefront>inventory": "M1360 822L1480 792Q1588 750 1572 650Q1552 556 1450 488",
  "orders>pricing": "M792 462L868 424Q915 398 938 318",
  "orders>inventory": "M792 462L890 416Q985 372 1072 328Q1120 306 1190 318",
  "orders>paygate (external)": "M760 468L710 560L650 640",
  "pricing>fx-rates (external)": "M1010 262L1130 210L1290 76",
};
const REST: Point = [820, 760];
const share = (value: number, all: number) => `${(value / all) * 100}%`;
const frame = ([x, y, w, h]: Box): CSSProperties => ({ left: share(x, WIDTH), top: share(y, HEIGHT), width: share(w, WIDTH), height: share(h, HEIGHT) });
export const short = (name: string) => name.replace(" (external)", "");

export function trouble(window: MetricWindow, slo: Health["slo"], name: Service): string {
  const service = window.services[name];
  if (service.restarts > 0) return "restarting";
  if (service.error_rate > slo.max_error_rate) return `${percent(service.error_rate)} failed`;
  if (service.p95_ms > slo.max_p95_ms) return `slow, ${Math.round(service.p95_ms)} ms`;
  return "";
}

/** The picture by day or night. A closed shop is a second picture on top that fades in. */
function Picture({ closed }: { closed: (name: Service) => boolean }) {
  return (
    <>
      <div className="bazaar-open absolute inset-0" />
      {(Object.keys(PLAN) as Service[]).map((name) => (
        <div key={name} className={`bazaar-shut bazaar-${name} absolute`} style={{ ...frame(PLAN[name].cut), opacity: closed(name) ? 1 : 0 }} />
      ))}
    </>
  );
}

function Board({ name, at: [x, y], problem, outside = false, clues = 0 }: { name: string; at: Point; problem: string; outside?: boolean; clues?: number }) {
  const text = outside ? "outside company" : problem || "open";
  return (
    <g textAnchor="middle" className={`board ${problem ? "board-bad" : ""}`}>
      <g className="town-large">
        <rect x={x - 88} y={y - 33} width={176} height={62} rx={5} />
        <text x={x} y={y - 6} className="wide text-[25px] font-bold">{short(name)}</text>
        <text x={x} y={y + 19} className={`text-[20px] font-semibold ${outside || problem ? "" : "board-good"}`}>{text}</text>
      </g>
      <g className="town-small">
        <rect x={x - 104} y={y - 34} width={208} height={62} rx={6} />
        <text x={x} y={y + 9} className="wide text-[37px] font-bold">{short(name)}</text>
      </g>
      {clues > 0 && <g key={clues} className="clue-count"><circle cx={x + 92} cy={y - 30} r={19} /><text x={x + 92} y={y - 21} className="text-[25px] font-bold">{clues}</text></g>}
    </g>
  );
}

function Plate({ name, at: [x, y], bad }: { name: string; at: Point; bad: boolean }) {
  return (
    <g className="board">
      <rect x={x - 116} y={y - 32} width={232} height={60} rx={6} />
      <circle cx={x - 94} cy={y - 2} r={10} className={bad ? "plate-bad" : "plate-good"} />
      <text x={x + 14} y={y + 8} textAnchor="middle" className="wide text-[30px] font-bold">{name}</text>
    </g>
  );
}

/** A real button over each painted sign. Pointing at it or focusing it explains what this shop is. */
function Sign({ name, at: [x, y], problem, calls, outside = false }: { name: string; at: Point; problem: string; calls: string[]; outside?: boolean }) {
  const side = x < 760 ? "sign-left" : x > 1250 ? "sign-right" : "";
  return (
    <div className={`sign ${side} ${y > 500 ? "sign-up" : ""}`} style={{ left: share(x, WIDTH), top: share(y, HEIGHT) }}>
      <button type="button" aria-label={`About ${short(name)}`} aria-describedby={`about-${short(name)}`} className="sign-button" />
      <div id={`about-${short(name)}`} role="tooltip" className="sign-card">
        <strong className="wide block text-lg leading-tight">{short(name)}</strong>
        <span className="mt-1 block">{SERVICE_JOB[short(name)]}</span>
        {!outside && <span className={`mt-1 block font-semibold ${problem ? "text-bad" : "text-good"}`}>{problem ? problem.replace(/^(\d+%) failed$/, "$1 of its requests fail") : "Working normally"}</span>}
        {calls.length > 0 && <span className="mt-1 block text-soft">Needs {calls.map(short).join(" and ").replace(/ and (?=.* and )/g, ", ")}.</span>}
      </div>
    </div>
  );
}

function Lantern({ at: [x, y], label }: { at: Point; label: string }) {
  return (
    <g className="lantern" style={{ transform: `translate(${x}px, ${y}px)` }}>
      <ellipse rx={150} ry={74} fill="url(#pool)" />
      <image href="/bazaar/lantern.webp" x={-34} y={-128} width={68} height={134} />
      {label && (
        <g textAnchor="middle" className="lantern-label">
          <g className="town-large"><rect x={-66} y={12} width={132} height={36} rx={18} /><text y={37} className="wide text-[22px] font-bold">{label}</text></g>
          <g className="town-small"><rect x={-88} y={12} width={176} height={50} rx={25} /><text y={48} className="wide text-[33px] font-bold">{label}</text></g>
        </g>
      )}
    </g>
  );
}

/** The shop as a bazaar: every service is a building, every call is a road. The lantern is the agent. */
export function ServiceMap({ window, slo, topology, focus, clues = {}, label = "checking", live = false, wide = false, quiet = false }: Props) {
  const names = Object.keys(topology) as Service[];
  const problems: Record<string, string> = Object.fromEntries(names.map((name) => [name, trouble(window, slo, name)]));
  const roads = names.flatMap((from) => topology[from].filter((to) => `${from}>${to}` in ROADS && !(quiet && to in OUTSIDE)).map((to) => ({ key: `${from}>${to}`, path: ROADS[`${from}>${to}`]!, bad: Boolean(problems[to]) })));
  const spoken = names.map((name) => `${name}: ${problems[name] || "working"}`).join(". ");
  const outside = quiet ? [] : Object.keys(OUTSIDE).filter((name) => names.some((from) => topology[from].includes(name)));
  return (
    <div className="town">
      <div className="relative overflow-hidden" style={{ aspectRatio: wide ? `${WIDTH} / ${HEIGHT}` : `${WIDTH - LEFT} / ${HEIGHT}` }}>
        <div className="absolute inset-y-0 right-0" style={{ width: wide ? "100%" : share(WIDTH, WIDTH - LEFT) }}>
          <Picture closed={(name) => Boolean(problems[name])} />
          <svg viewBox={`0 0 ${WIDTH} ${HEIGHT}`} role="img" aria-label={`Service map. ${spoken}.${focus ? ` ${label}: ${focus}.` : ""}`} className="absolute inset-0 size-full">
            <defs><radialGradient id="pool"><stop stopColor="#ffd68a" stopOpacity={0.75} /><stop offset={0.45} stopColor="#ffb95a" stopOpacity={0.28} /><stop offset={1} stopColor="#ffb95a" stopOpacity={0} /></radialGradient></defs>
            {roads.map((r) => (
              <g key={r.key} className={r.bad ? "road road-bad" : "road"} fill="none" strokeLinecap="round" strokeLinejoin="round">
                <path d={r.path} strokeWidth={16} strokeOpacity={0.2} />
                <path d={r.path} strokeWidth={3.5} strokeOpacity={0.75} strokeDasharray="2 13" />
              </g>
            ))}
            {live && roads.flatMap((r, i) => [0, 1].map((n) => (
              <circle key={`${r.key}-${n}`} className={`town-packet ${r.bad ? "packet-bad" : ""}`} r={7}>
                <animateMotion path={r.path} dur="3.6s" begin={`${-(i * 0.57 + n * 1.8).toFixed(2)}s`} repeatCount="indefinite" />
              </circle>
            )))}
            {outside.map((name) => <Board key={name} name={name} at={OUTSIDE[name]!} problem="" outside />)}
            {names.map((name) => quiet ? <Plate key={name} name={name} at={PLAN[name].board} bad={Boolean(problems[name])} /> : <Board key={name} name={name} at={PLAN[name].board} problem={problems[name] ?? ""} clues={clues[name]} />)}
            <Lantern at={focus ? PLAN[focus].lantern : REST} label={focus ? label : ""} />
          </svg>
          {outside.map((name) => <Sign key={name} name={name} at={OUTSIDE[name]!} problem="" calls={[]} outside />)}
          {names.map((name) => <Sign key={name} name={name} at={PLAN[name].board} problem={problems[name] ?? ""} calls={topology[name]} />)}
        </div>
      </div>
      {/* On a narrow screen the boards show only names, so the exact states stand below. */}
      {!quiet && <ul className="town-small flex-wrap gap-x-4 px-3 py-2 text-base">
        {names.map((name) => <li key={name} className="inline-block pr-4"><span className="font-bold">{name}</span> <span className={problems[name] ? "text-bad" : "text-good"}>{problems[name] || "open"}</span></li>)}
      </ul>}
    </div>
  );
}

/** One shop cut out of the same picture. It repeats what the text next to it says, so it is hidden from screen readers. */
const CLOSE: Record<Service, Box> = { pricing: [800, 0, 330, 330], orders: [530, 70, 400, 400], inventory: [1120, 100, 440, 440], storefront: [895, 300, 580, 580] };
export function Shop({ name, shut = false }: { name: string; shut?: boolean }) {
  const known = (name in PLAN ? name : "storefront") as Service;
  const [x, y, w, h] = CLOSE[known];
  return (
    <div aria-hidden className="relative aspect-square w-full overflow-hidden rounded-lg">
      <div className="absolute" style={{ width: share(WIDTH, w), height: share(HEIGHT, h), left: `-${share(x, w)}`, top: `-${share(y, h)}` }}><Picture closed={(n) => shut && n === known} /></div>
    </div>
  );
}

/** The same facts as exact numbers. */
export function ServiceNumbers({ window }: { window: MetricWindow }) {
  return (
    <details className="text-sm">
      <summary className="link inline-block py-1">Exact numbers</summary>
      <table className="w-full text-left tabular-nums">
        <thead><tr className="border-b border-soft"><th className="py-1">Service</th><th>Version</th><th>Failed</th><th>Slowest 5%</th></tr></thead>
        <tbody>
          {Object.entries(window.services).map(([name, s]) => (
            <tr key={name} className="border-b border-line"><td className="py-1">{name}</td><td>{s.version}</td><td>{percent(s.error_rate)}</td><td>{Math.round(s.p95_ms)} ms</td></tr>
          ))}
        </tbody>
      </table>
    </details>
  );
}
