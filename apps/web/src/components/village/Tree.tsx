import type { TreeKind } from "@/lib/customize";

const INK = "#4A3651";

/** 땅 테마마다 다른 나무. 원점 = 밑동 */
export function Tree({ kind, x, y, s = 1 }: { kind: TreeKind; x: number; y: number; s?: number }) {
  const trunk = <rect x={-1.6} y={-7} width={3.2} height={7} rx={1} fill="#9A6A40" />;
  let crown: React.ReactNode;
  switch (kind) {
    case "pine":
    case "snowpine": {
      const snow = kind === "snowpine";
      crown = (
        <g stroke={INK} strokeWidth={0.6} strokeLinejoin="round">
          <path d="M-9 -6 L0 -18 L9 -6 Z" fill={snow ? "#5FA98C" : "#4FAE8A"} />
          <path d="M-7 -13 L0 -24 L7 -13 Z" fill={snow ? "#6DB898" : "#62C29B"} />
          {snow && <path d="M-4.6 -16.6 L0 -24 L4.6 -16.6 q-2.3 1.4 -4.6 0 q-2.3 1.4 -4.6 0z" fill="#fff" stroke="none" />}
          {snow && <path d="M-6 -9 q3 1.6 6 0 q3 1.6 6 0 L4 -11 L-4 -11z" fill="#fff" stroke="none" />}
        </g>
      );
      break;
    }
    case "palm":
      crown = (
        <g>
          <path d="M0 0 q-2 -10 1 -19" stroke="#B5844F" strokeWidth={2.6} fill="none" strokeLinecap="round" />
          {[-150, -110, -70, -30].map((a) => (
            <ellipse key={a} cx={1} cy={-19} rx={7.5} ry={2.2} fill="#5FC08F" stroke={INK} strokeWidth={0.5} transform={`rotate(${a + 90} 1 -19) translate(0 -5)`} />
          ))}
          <circle cx={1} cy={-18} r={1.4} fill="#9A6A40" />
        </g>
      );
      return <g transform={`translate(${x} ${y}) scale(${s})`}>{crown}</g>;
    default: {
      const color = kind === "cherry" ? ["#FFB8CC", "#FFD3E0"] : kind === "maple" ? ["#F59A54", "#FFC27A"] : ["#6FCB9F", "#9BE3C8"];
      crown = (
        <g>
          <circle cx={0} cy={-13} r={8} fill={color[0]} stroke={INK} strokeWidth={0.6} />
          <circle cx={-5} cy={-10} r={5} fill={color[0]} stroke={INK} strokeWidth={0.6} />
          <circle cx={5} cy={-10} r={5} fill={color[0]} stroke={INK} strokeWidth={0.6} />
          <circle cx={-2} cy={-15} r={3.4} fill={color[1]} />
          {kind === "cherry" && <><circle cx={3} cy={-9} r={1} fill="#fff" /><circle cx={-4} cy={-12} r={1} fill="#fff" /></>}
        </g>
      );
    }
  }
  return (
    <g transform={`translate(${x} ${y}) scale(${s})`}>
      <ellipse cx={0} cy={0.5} rx={6} ry={1.6} fill={INK} opacity={0.12} />
      {trunk}
      {crown}
    </g>
  );
}
