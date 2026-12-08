/** 크레인: 최근 7일 안에 작업일이 있으면 노랗게 흔들리고, 없으면 회색으로 멈춰 'z'를 띄운다 */
export function Crane({ x, baseY, topY, active }: { x: number; baseY: number; topY: number; active: boolean }) {
  const c = active ? "#F2B630" : "#B7AFBD";
  const jibY = topY;
  return (
    <g>
      {/* 기둥 (격자) */}
      <rect x={x - 2} y={jibY} width={4} height={baseY - jibY} fill={c} rx={1} />
      {Array.from({ length: Math.floor((baseY - jibY) / 8) }, (_, i) => (
        <line key={i} x1={x - 2} y1={jibY + i * 8 + 2} x2={x + 2} y2={jibY + i * 8 + 8} stroke="#fff" strokeWidth={0.8} opacity={0.7} />
      ))}
      {/* 팔 */}
      <rect x={x - 30} y={jibY - 3} width={38} height={4} fill={c} rx={2} />
      <rect x={x + 3} y={jibY - 6} width={6} height={6} fill={c} rx={1.5} />
      {/* 갈고리 */}
      <g className={active ? "anim-swing" : undefined}>
        <line x1={x - 24} y1={jibY + 1} x2={x - 24} y2={jibY + 14} stroke="#4A3651" strokeWidth={0.8} />
        <rect x={x - 28} y={jibY + 14} width={8} height={5} rx={1.5} fill={active ? "#FF9EBB" : "#D9D2DD"} />
      </g>
      {!active && (
        <text x={x + 8} y={jibY - 8} fontSize={9} fill="#75607E" fontFamily="var(--font-display)">
          z z
        </text>
      )}
    </g>
  );
}
