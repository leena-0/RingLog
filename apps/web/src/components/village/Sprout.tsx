/**
 * Ringtopia 마스코트 '새싹 인부'. 공사 중인 목표 옆에 참여자 수만큼 선다.
 * active면 통통 뛰고, 크레인이 멈추면 졸린 눈이 된다.
 */
export function Sprout({ x, y, active, scale = 1 }: { x: number; y: number; active: boolean; scale?: number }) {
  return (
    <g transform={`translate(${x} ${y}) scale(${scale})`}>
      <g className={active ? "anim-bob" : undefined}>
        {/* 잎 */}
        <ellipse cx={-2.6} cy={-12.5} rx={2.6} ry={1.4} fill="#6FCB9F" transform="rotate(-30 -2.6 -12.5)" />
        <ellipse cx={2.6} cy={-12.5} rx={2.6} ry={1.4} fill="#4FAE8A" transform="rotate(30 2.6 -12.5)" />
        <line x1={0} y1={-11} x2={0} y2={-9} stroke="#4FAE8A" strokeWidth={1} />
        {/* 몸 */}
        <ellipse cx={0} cy={-4.5} rx={5.2} ry={5.4} fill="#FFF3D6" stroke="#4A3651" strokeWidth={0.9} />
        {/* 안전모 */}
        <path d="M-4.6 -6.4 Q0 -11.6 4.6 -6.4 Z" fill="#FFD25E" stroke="#4A3651" strokeWidth={0.7} />
        {/* 눈 */}
        {active ? (
          <>
            <circle cx={-1.8} cy={-4} r={0.7} fill="#4A3651" />
            <circle cx={1.8} cy={-4} r={0.7} fill="#4A3651" />
          </>
        ) : (
          <>
            <line x1={-2.6} y1={-4} x2={-1} y2={-4} stroke="#4A3651" strokeWidth={0.7} strokeLinecap="round" />
            <line x1={1} y1={-4} x2={2.6} y2={-4} stroke="#4A3651" strokeWidth={0.7} strokeLinecap="round" />
          </>
        )}
        {/* 볼 */}
        <circle cx={-3.2} cy={-2.6} r={0.9} fill="#FF9EBB" opacity={0.8} />
        <circle cx={3.2} cy={-2.6} r={0.9} fill="#FF9EBB" opacity={0.8} />
      </g>
    </g>
  );
}

/** HTML 안에서 쓰는 큰 마스코트 (로그인·빈 화면) */
export function SproutBadge({ size = 72, sleepy = false }: { size?: number; sleepy?: boolean }) {
  return (
    <svg width={size} height={size} viewBox="-10 -16 20 18" aria-hidden="true">
      <Sprout x={0} y={0} active={!sleepy} />
    </svg>
  );
}
