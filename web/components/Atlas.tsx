/** A drawn map for the page about the owner's other app. Contour lines come from a formula, the route is the order of the check. */
const STOPS = [[120, 330, "Is it up?"], [330, 215, "What fails?"], [545, 270, "What changed?"], [735, 120, "You decide"]] as const;

function ring(x: number, y: number, radius: number, seed: number) {
  const points = Array.from({ length: 48 }, (_, i) => {
    const angle = (i / 48) * 2 * Math.PI;
    const r = radius * (1 + 0.16 * Math.sin(3 * angle + seed) + 0.09 * Math.sin(5 * angle - seed * 2) + 0.05 * Math.cos(2 * angle + radius / 90));
    return `${(x + r * 1.35 * Math.cos(angle)).toFixed(1)} ${(y + r * 0.8 * Math.sin(angle)).toFixed(1)}`;
  });
  return `M${points.join("L")}Z`;
}

const HILLS = [[610, 110, 0.7], [230, 330, 2.4], [820, 380, 4.1]] as const;

export function Atlas() {
  return (
    <svg viewBox="0 0 860 460" role="img" aria-label={`Route of a check: ${STOPS.map(([, , name]) => name).join(", then ")}`} className="block w-full">
      <g fill="none" stroke="var(--contour)">
        {HILLS.flatMap(([x, y, seed]) => Array.from({ length: 9 }, (_, i) => <path key={`${x}-${i}`} d={ring(x, y, 24 + i * 25, seed)} strokeWidth={i % 4 === 0 ? 1.8 : 0.9} />))}
      </g>
      <path d="M0 150C140 190 180 90 330 120S520 400 690 360 800 250 860 270" fill="none" stroke="var(--river)" strokeWidth={13} strokeLinecap="round" />
      <path d={`M${STOPS[0][0]} ${STOPS[0][1]}Q210 210 ${STOPS[1][0]} ${STOPS[1][1]}T${STOPS[2][0]} ${STOPS[2][1]}T${STOPS[3][0]} ${STOPS[3][1]}`} fill="none" stroke="var(--color-accent)" strokeWidth={5} strokeDasharray="13 10" />
      {STOPS.map(([x, y, name], i) => (
        <g key={name}>
          <ellipse cx={x} cy={y + 3} rx={15} ry={6} fill="#0005" />
          <path d={`M${x} ${y}c-22-26-24-54 0-56 24 2 22 30 0 56z`} fill={i === 3 ? "var(--color-good)" : "var(--color-accent)"} stroke="var(--color-panel)" strokeWidth={3} />
          <circle cx={x} cy={y - 35} r={8} fill="var(--color-panel)" />
          <text x={x} y={y + 32} textAnchor="middle" className="wide text-[23px] font-bold" fill="var(--color-ink)" stroke="var(--color-panel)" strokeWidth={6} paintOrder="stroke">{name}</text>
        </g>
      ))}
    </svg>
  );
}
