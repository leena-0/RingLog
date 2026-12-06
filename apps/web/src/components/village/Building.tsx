import type { Goal } from "@/lib/api/types";
import { Crane } from "./Crane";
import { Character } from "../character/Character";
import type { BUILDING_COLORS } from "./palette";

const W = 40;
const FLOOR_H = 15;
const MAX_DRAWN = 6;

interface Props {
  goal: Goal;
  x: number; // 건물 가운데
  baseY: number; // 땅 높이
  color: (typeof BUILDING_COLORS)[number];
  onSelect?: () => void;
  meId?: number;
  onHoverWorker?: (name: string | null, x: number, y: number) => void;
}

/** 목표 하나 = 건물 하나. 부지 → 골조 → 층 → 완공 */
export function Building({ goal, x, baseY, color, onSelect, meId, onHoverWorker }: Props) {
  const left = x - W / 2;
  const drawn = Math.min(goal.floors, MAX_DRAWN);
  const topOfFloors = baseY - drawn * FLOOR_H;
  const done = goal.stage === "completed";
  const building = goal.stage === "frame" || goal.stage === "building";
  const progress = (5 - goal.nextFloorIn) / 5;
  const ghostTop = topOfFloors - FLOOR_H;
  const highest = done ? topOfFloors - 16 : building ? ghostTop : baseY - 18;
  const label = done ? "완공" : goal.stage === "lot" ? "부지" : goal.floors === 0 ? "골조" : `${goal.floors}층`;
  const titleLines = goal.title.match(/.{1,7}/gu) ?? [goal.title];
  const titleHeight = titleLines.length * 8 + 6;
  const otherMembers = goal.members.filter((member) => member.userId !== meId);

  return (
    <g
      role={onSelect ? "link" : undefined}
      tabIndex={onSelect ? 0 : undefined}
      aria-label={`${goal.title}, ${label}, 작업일 ${goal.workDays}일`}
      onClick={onSelect}
      onKeyDown={(e) => (e.key === "Enter" || e.key === " ") && onSelect?.()}
      style={onSelect ? { cursor: "pointer", outline: "none" } : undefined}
    >
      {/* 그림자 */}
      <ellipse cx={x} cy={baseY + 2} rx={W / 2 + 6} ry={4} fill="#4A3651" opacity={0.12} />

      {goal.stage === "lot" && (
        <g>
          <rect x={left - 2} y={baseY - 10} width={W + 4} height={12} rx={4} fill="#F4FFF9" stroke="#4FAE8A" strokeDasharray="3 2" strokeWidth={1.2} />
          <line x1={x + 12} y1={baseY - 4} x2={x + 12} y2={baseY - 22} stroke="#9A6A40" strokeWidth={1.6} />
          <rect x={x + 2} y={baseY - 30} width={22} height={11} rx={3} fill="#EDCF9F" stroke="#9A6A40" strokeWidth={1} />
          <text x={x + 13} y={baseY - 22} fontSize={7} textAnchor="middle" fill="#4A3651" fontFamily="var(--font-display)">부지</text>
        </g>
      )}

      {/* 층 */}
      {Array.from({ length: drawn }, (_, i) => {
        const y = baseY - (i + 1) * FLOOR_H;
        return (
          <g key={i}>
            <rect x={left} y={y} width={W} height={FLOOR_H} rx={i === 0 ? 3 : 2} fill={color.wall} stroke="#4A3651" strokeWidth={0.9} />
            <rect x={left + 6} y={y + 4} width={8} height={7} rx={2} fill={done ? "#FFE28A" : color.trim} stroke="#4A3651" strokeWidth={0.6} />
            {i === 0 ? (
              <path d={`M${x + 4} ${baseY} v-9 a4 4 0 0 1 8 0 v9`} fill={color.roof} stroke="#4A3651" strokeWidth={0.6} />
            ) : (
              <rect x={left + 26} y={y + 4} width={8} height={7} rx={2} fill={done ? "#FFE28A" : color.trim} stroke="#4A3651" strokeWidth={0.6} />
            )}
          </g>
        );
      })}
      {goal.floors > MAX_DRAWN && (
        <text x={x} y={topOfFloors + 10} fontSize={8} textAnchor="middle" fill="#4A3651" fontFamily="var(--font-display)">+{goal.floors - MAX_DRAWN}</text>
      )}

      {/* 공사 중인 다음 층: 점선 + 진행률 */}
      {building && (
        <g>
          {goal.stage === "frame" && (
            <rect x={left} y={baseY - 3} width={W} height={3} rx={1} fill="#C9A06A" />
          )}
          <rect x={left} y={ghostTop} width={W * progress} height={FLOOR_H} fill={color.wall} opacity={0.45} />
          <rect x={left} y={ghostTop} width={W} height={FLOOR_H} rx={2} fill="none" stroke="#4A3651" strokeDasharray="2.5 2" strokeWidth={0.9} />
          <line x1={left + 3} y1={ghostTop} x2={left + 3} y2={ghostTop + FLOOR_H} stroke="#E2AD37" strokeWidth={1.2} />
          <line x1={left + W - 3} y1={ghostTop} x2={left + W - 3} y2={ghostTop + FLOOR_H} stroke="#E2AD37" strokeWidth={1.2} />
          <line x1={left + 3} y1={ghostTop + FLOOR_H} x2={left + W - 3} y2={ghostTop} stroke="#E2AD37" strokeWidth={0.8} />
        </g>
      )}

      {/* 완공: 지붕 + 깃발 + 반짝 */}
      {done && (
        <g>
          <path d={`M${left - 4} ${topOfFloors} L${x} ${topOfFloors - 16} L${left + W + 4} ${topOfFloors} Z`} fill={color.roof} stroke="#4A3651" strokeWidth={0.9} strokeLinejoin="round" />
          <line x1={x} y1={topOfFloors - 16} x2={x} y2={topOfFloors - 28} stroke="#4A3651" strokeWidth={0.9} />
          <path d={`M${x} ${topOfFloors - 28} l9 3 l-9 3 Z`} fill="#FF9EBB" />
          <path className="anim-twinkle" d={`M${left - 8} ${topOfFloors - 6} l1.5 3.5 l3.5 1.5 l-3.5 1.5 l-1.5 3.5 l-1.5 -3.5 l-3.5 -1.5 l3.5 -1.5 Z`} fill="#FFE28A" />
          <path className="anim-twinkle" style={{ animationDelay: "0.6s" }} d={`M${left + W + 8} ${topOfFloors + 6} l1.2 2.8 l2.8 1.2 l-2.8 1.2 l-1.2 2.8 l-1.2 -2.8 l-2.8 -1.2 l2.8 -1.2 Z`} fill="#FFE28A" />
        </g>
      )}

      {building && <Crane x={left + W + 7} baseY={baseY} topY={ghostTop - 12} active={goal.craneActive} />}

      {/* 목표 이름 */}
      <g transform={`translate(${x} ${highest - titleHeight - 8})`}>
        <rect x={-27} width={54} height={titleHeight} rx={5} fill="#fff" stroke="#4A3651" strokeWidth={0.8} />
        <text y={10} fontSize={7} textAnchor="middle" fill="#4A3651" fontFamily="var(--font-display)">
          {titleLines.map((line, i) => <tspan key={i} x={0} dy={i ? 8 : 0}>{line}</tspan>)}
        </text>
      </g>

      {/* 인부: 함께 작업하는 다른 참여자만 */}
      {goal.stage !== "completed" &&
        otherMembers.map((m, j) => (
          <g key={m.userId} role={onHoverWorker ? "button" : undefined} tabIndex={onHoverWorker ? 0 : undefined} aria-label={`${goal.title} 참여자 ${m.name}`} onMouseEnter={() => onHoverWorker?.(m.name, left + 3 + j * 12, baseY - 2)} onMouseLeave={() => onHoverWorker?.(null, 0, 0)} onFocus={() => onHoverWorker?.(m.name, left + 3 + j * 12, baseY - 2)} onBlur={() => onHoverWorker?.(null, 0, 0)} onClick={(e) => { e.stopPropagation(); onHoverWorker?.(m.name, left + 3 + j * 12, baseY - 2); }} onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); e.stopPropagation(); onHoverWorker?.(m.name, left + 3 + j * 12, baseY - 2); } }} style={onHoverWorker ? { cursor: "pointer" } : undefined}>
            <circle cx={left + 3 + j * 12} cy={baseY + 3} r={9} fill="transparent" />
            <Character
              kind={m.characterId}
              outfitId={m.outfitId}
              x={left + 3 + j * 12}
              y={baseY + 13}
              scale={0.5}
              hardHat
              active={goal.craneActive}
              sleepy={!goal.craneActive}
              flip={j % 2 === 1}
            />
          </g>
        ))}
    </g>
  );
}
