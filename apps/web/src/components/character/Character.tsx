import { outfitColor } from "@/lib/customize";

interface Props {
  kind: string | null | undefined; // CHARACTERS id
  outfitId?: string | null;
  x?: number;
  y?: number; // 발 위치
  scale?: number;
  hardHat?: boolean; // 공사 중인 인부
  active?: boolean; // 통통 뛰기 (크레인 가동)
  sleepy?: boolean;
  flip?: boolean;
}

const INK = "#4A3651";

/** 모자만 바뀌는 2등신 캐릭터. Ringtopia 전용으로 그린 원작 디자인. 원점 = 발 */
export function Character({ kind, outfitId, x = 0, y = 0, scale = 1, hardHat, active, sleepy, flip }: Props) {
  const outfit = outfitColor(outfitId);
  return (
    <g transform={`translate(${x} ${y}) scale(${flip ? -scale : scale} ${scale})`}>
      <g className={active ? "anim-bob" : undefined}>
        <ellipse cx={0} cy={0.6} rx={6.5} ry={1.6} fill={INK} opacity={0.15} />
        {/* 다리 */}
        <rect x={-3.6} y={-4.4} width={3} height={4.4} rx={1.4} fill="#6B5A73" />
        <rect x={0.6} y={-4.4} width={3} height={4.4} rx={1.4} fill="#6B5A73" />
        {/* 팔 */}
        <ellipse cx={-6} cy={-8.2} rx={1.8} ry={2.6} fill={outfit} stroke={INK} strokeWidth={0.7} transform="rotate(18 -6 -8.2)" />
        <ellipse cx={6} cy={-8.2} rx={1.8} ry={2.6} fill={outfit} stroke={INK} strokeWidth={0.7} transform="rotate(-18 6 -8.2)" />
        {/* 몸 */}
        <rect x={-5.4} y={-12.4} width={10.8} height={8.6} rx={3.6} fill={outfit} stroke={INK} strokeWidth={0.8} />
        <rect x={-1.6} y={-11} width={3.2} height={2} rx={1} fill="#fff" opacity={0.7} />
        {/* 머리 */}
        <circle cx={0} cy={-19.5} r={8.4} fill="#FFE9D6" stroke={INK} strokeWidth={0.9} />
        <path d="M-8.4 -19.6 a8.4 8.4 0 0 1 16.8 0 q-3 -2.6 -6 -1.6 q-2.4 -2 -4.8 -0.4 q-3 -1.2 -6 2z" fill="#7A5240" />
        {/* 얼굴 */}
        {sleepy ? (
          <>
            <path d="M-4 -17.6 q1 0.9 2 0" stroke={INK} strokeWidth={0.8} fill="none" strokeLinecap="round" />
            <path d="M2 -17.6 q1 0.9 2 0" stroke={INK} strokeWidth={0.8} fill="none" strokeLinecap="round" />
          </>
        ) : (
          <>
            <ellipse cx={-3} cy={-17.4} rx={1.15} ry={1.5} fill={INK} />
            <ellipse cx={3} cy={-17.4} rx={1.15} ry={1.5} fill={INK} />
            <circle cx={-2.6} cy={-17.9} r={0.4} fill="#fff" />
            <circle cx={3.4} cy={-17.9} r={0.4} fill="#fff" />
          </>
        )}
        <circle cx={-5.2} cy={-15} r={1.3} fill="#FF9EBB" opacity={0.7} />
        <circle cx={5.2} cy={-15} r={1.3} fill="#FF9EBB" opacity={0.7} />
        <path d="M-1 -14.6 q1 0.9 2 0" stroke={INK} strokeWidth={0.7} fill="none" strokeLinecap="round" />
        {hardHat ? <HardHat /> : <Hat kind={kind ?? "sprout"} />}
      </g>
    </g>
  );
}

function HardHat() {
  return (
    <g>
      <path d="M-8.2 -23 a8.2 7 0 0 1 16.4 0 z" fill="#FFD25E" stroke={INK} strokeWidth={0.8} />
      <rect x={-9.6} y={-23.6} width={19.2} height={2} rx={1} fill="#F2B630" stroke={INK} strokeWidth={0.6} />
      <rect x={-1} y={-29.6} width={2} height={6} rx={1} fill="#F2B630" />
    </g>
  );
}

function Hat({ kind }: { kind: string }) {
  switch (kind) {
    case "acorn":
      return (
        <g>
          <path d="M-9.4 -22.4 a9.4 7.6 0 0 1 18.8 0 q-9.4 2.4 -18.8 0z" fill="#B07A45" stroke={INK} strokeWidth={0.8} />
          <path d="M-6 -26 l12 0 M-7.5 -23.6 l15 0 M-3 -29 l6 0" stroke="#8C5A2E" strokeWidth={0.6} />
          <rect x={-0.8} y={-32.6} width={1.6} height={3.4} rx={0.8} fill="#7A4A25" />
        </g>
      );
    case "mushroom":
      return (
        <g>
          <path d="M-11 -22 a11 8.6 0 0 1 22 0 q-11 2.6 -22 0z" fill="#FF8C8C" stroke={INK} strokeWidth={0.8} />
          <circle cx={-5} cy={-26} r={1.6} fill="#fff" />
          <circle cx={3} cy={-28} r={1.9} fill="#fff" />
          <circle cx={6.6} cy={-24.2} r={1.3} fill="#fff" />
          <circle cx={-1} cy={-24} r={1} fill="#fff" />
        </g>
      );
    case "cloud":
      return (
        <g fill="#FFFFFF" stroke={INK} strokeWidth={0.8}>
          <circle cx={-5.2} cy={-24.2} r={4} />
          <circle cx={5.2} cy={-24.2} r={4} />
          <circle cx={0} cy={-27} r={5.2} />
          <path d="M-8 -22.4 h16" stroke="#fff" strokeWidth={2.6} />
        </g>
      );
    case "blossom":
      return (
        <g>
          <path d="M-8.4 -21.6 a8.4 6 0 0 1 16.8 0z" fill="#FFC8DA" stroke={INK} strokeWidth={0.7} />
          {[0, 72, 144, 216, 288].map((d) => (
            <ellipse key={d} cx={0} cy={-29} rx={2.2} ry={3.2} fill="#FF9EBB" stroke={INK} strokeWidth={0.5} transform={`rotate(${d} 0 -26)`} />
          ))}
          <circle cx={0} cy={-26} r={1.6} fill="#FFE28A" />
        </g>
      );
    case "berry":
      return (
        <g>
          <path d="M-9 -21.8 q0 -9 9 -9.6 q9 0.6 9 9.6 q-9 2.4 -18 0z" fill="#FF7A8E" stroke={INK} strokeWidth={0.8} />
          {[[-4, -25], [0, -27.6], [4, -25], [-1.6, -23.4], [2.4, -23.4]].map(([cx, cy]) => (
            <ellipse key={`${cx}${cy}`} cx={cx} cy={cy} rx={0.5} ry={0.8} fill="#FFE9A8" />
          ))}
          <path d="M0 -31 l-4 -1.4 l2.4 2.6 l-3.2 1.2 l4.8 0.2 l0 0 l4.8 -0.2 l-3.2 -1.2 l2.4 -2.6z" fill="#6FCB9F" stroke={INK} strokeWidth={0.5} />
        </g>
      );
    default: // sprout
      return (
        <g>
          <path d="M-10 -21.6 q0 -9.6 10 -10 q10 0.4 10 10 q-10 2.6 -20 0z" fill="#86D39A" stroke={INK} strokeWidth={0.8} />
          <path d="M0 -31.4 v-3" stroke="#4FAE8A" strokeWidth={1} />
          <ellipse cx={-2.6} cy={-35.4} rx={2.8} ry={1.5} fill="#6FCB9F" stroke={INK} strokeWidth={0.5} transform="rotate(-25 -2.6 -35.4)" />
          <ellipse cx={2.6} cy={-35.4} rx={2.8} ry={1.5} fill="#4FAE8A" stroke={INK} strokeWidth={0.5} transform="rotate(25 2.6 -35.4)" />
        </g>
      );
  }
}

/** HTML 안에서 쓰는 캐릭터 그림 */
export function CharacterBadge({ kind, outfitId, size = 64, hardHat, sleepy, ring = false, label }: { kind?: string | null; outfitId?: string | null; size?: number; hardHat?: boolean; sleepy?: boolean; ring?: boolean; label?: string }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="-14 -38 28 40"
      role={label ? "img" : undefined}
      aria-label={label}
      aria-hidden={label ? undefined : true}
      className={ring ? "rounded-full bg-sky-soft border-2 border-paper" : undefined}
    >
      <Character kind={kind} outfitId={outfitId} hardHat={hardHat} sleepy={sleepy} />
    </svg>
  );
}
