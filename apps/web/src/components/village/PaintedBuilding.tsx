import type { Goal } from "@/lib/api/types";
import { DAYS_PER_FLOOR } from "@/lib/rules";
import { ArtSprite, FloorArt, PaintedCharacter } from "./ArtSprite";

export const FLOOR_HEIGHT = 27;
export const GROUND_HEIGHT = 48;
/** 마을에서 건물을 키워 그리는 배율 (밑동 기준) */
export const BUILDING_SCALE = 1.3;
export function buildingHeight(goal: Goal) { return (Math.max(0, goal.floors - 1) * FLOOR_HEIGHT + GROUND_HEIGHT + 50) * BUILDING_SCALE; }
/** 이름표를 놓을 높이: 밑동(y)에서 지붕·크레인 위까지 */
export function labelOffset(goal: Goal) {
  const builtHeight = goal.floors > 0 ? GROUND_HEIGHT + (goal.floors - 1) * FLOOR_HEIGHT : 0;
  const constructing = goal.stage === "frame" || goal.stage === "building";
  // 공사 중엔 크레인 위로, 공사가 멈췄으면 "공사 중단" 표시 위로
  const extra = constructing ? (goal.craneActive ? 90 : 112) : 40;
  return (builtHeight + extra) * BUILDING_SCALE;
}

export function PaintedBuilding({ goal, x, y, meId, onSelect, onHover }: {
  goal: Goal; x: number; y: number; meId?: number; onSelect?: () => void;
  onHover: (name: string | null, x: number, y: number) => void;
}) {
  const S = BUILDING_SCALE;
  // 배율을 적용한 그룹 안의 좌표를 장면 좌표로 바꿔 툴팁 위치를 맞춘다
  const world = (px: number, py: number) => [x + (px - x) * S, y + (py - y) * S] as const;
  const tip = (name: string | null, px: number, py: number) => { const [wx, wy] = world(px, py); onHover(name, wx, wy); };
  const completed = goal.stage === "completed";
  const constructing = goal.stage === "frame" || goal.stage === "building";
  const variant = goal.companyGoalId % 3;
  const builtHeight = goal.floors > 0 ? GROUND_HEIGHT + (goal.floors - 1) * FLOOR_HEIGHT : 0;
  const top = y - builtHeight;
  const progress = Math.max(0, Math.min(1, (DAYS_PER_FLOOR - goal.nextFloorIn) / DAYS_PER_FLOOR));
  return <g transform={`translate(${x} ${y}) scale(${S}) translate(${-x} ${-y})`}>
    <g role={onSelect ? "link" : undefined} tabIndex={onSelect ? 0 : undefined} aria-label={`${goal.title}, ${goal.floors}층, ${goal.workDays}작업일`} onClick={onSelect} onKeyDown={(e) => { if (e.key === "Enter") onSelect?.(); }} className="painted-goal">
      <ellipse cx={x} cy={y + 2} rx={62} ry={13} fill="#4d5535" opacity={0.16} />
      <g className="goal-body" style={{ transformOrigin: `${x}px ${y}px` }}>
      {goal.floors === 0 && <ArtSprite cell={3} x={x - 58} y={y - 48} width={116} height={65} />}
      {goal.floors > 0 && <FloorArt variant={variant} part={0} x={x - 49} y={y - GROUND_HEIGHT} width={98} height={GROUND_HEIGHT} />}
      {Array.from({ length: Math.max(0, goal.floors - 1) }, (_, floor) => <FloorArt key={floor} variant={variant} part={1} x={x - 49} y={y - GROUND_HEIGHT - (floor + 1) * FLOOR_HEIGHT} width={98} height={FLOOR_HEIGHT + 1} />)}
      {completed && <FloorArt variant={variant} part={2} x={x - 55} y={top - 34} width={110} height={36} />}
      {constructing && <>
        <ArtSprite cell={4} x={x - 54} y={top - 48} width={108} height={51} />
        <svg x={x - 49} y={top - FLOOR_HEIGHT} width={98} height={FLOOR_HEIGHT} viewBox={`0 0 98 ${FLOOR_HEIGHT}`} overflow="hidden">
          <svg y={FLOOR_HEIGHT * (1 - progress)} width={98} height={FLOOR_HEIGHT * progress} overflow="hidden">
            <FloorArt variant={variant} part={1} x={0} y={-FLOOR_HEIGHT * (1 - progress)} width={98} height={FLOOR_HEIGHT} />
          </svg>
        </svg>
      </>}
      {completed && <ArtSprite cell={14} x={x - 64} y={y - 28} width={30} />}
      </g>
    </g>
    {constructing && <PaintedCrane x={x + 67} baseY={y} topY={top - 70} active={goal.craneActive} />}
    {goal.stage === "lot" && <ArtSprite cell={9} x={x + 35} y={y - 16} width={38} height={26} />}
    {goal.stage !== "lot" && goal.members.filter((m) => m.userId !== meId).map((member, i) => <g key={member.userId} tabIndex={0} role="button" aria-label={member.name} onMouseEnter={() => tip(member.name, x - 42 + i * 32, y - 25)} onMouseLeave={() => onHover(null, 0, 0)} onFocus={() => tip(member.name, x - 42 + i * 32, y - 25)} onBlur={() => onHover(null, 0, 0)}>
      <PaintedCharacter person={member.personId} kind={member.characterId} outfitId={member.outfitId} worker={constructing} x={x - 42 + i * 32} y={y + 24} size={48} active={constructing && goal.craneActive} />
    </g>)}
  </g>;
}

export function PaintedCrane({ x, baseY, topY, active }: { x: number; baseY: number; topY: number; active: boolean }) {
  return <g className={active ? "painted-crane is-active" : "painted-crane"} aria-label={active ? "크레인 가동 중" : "공사 중단"}>
    <ArtSprite rect={[682, 322, 178, 292]} x={x - 19} y={topY + 10} width={38} height={baseY - topY} />
    <g transform={`translate(${x} ${topY})`}>
      <g className="crane-turntable">
        <ArtSprite rect={[906, 394, 348, 144]} x={-28} y={-10} width={100} height={38} />
        <g transform="translate(53 8)"><g className="crane-hoist">
          <line y1={0} y2={26} stroke="#8b8171" strokeWidth={1.3} />
          <ArtSprite rect={[110, 630, 104, 284]} x={-5} y={20} width={10} height={26} />
          <ArtSprite rect={[330, 674, 280, 205]} x={-15} y={42} width={30} height={19} />
        </g></g>
      </g>
    </g>
    {!active && <g transform={`translate(${x} ${topY - 17})`}><rect x={-22} y={-12} width={44} height={16} rx={8} fill="#ede5d9" /><text textAnchor="middle" fontSize={9} fill="#78644e">공사 중단</text></g>}
  </g>;
}
