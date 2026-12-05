"use client";

import { useId } from "react";
import type { Village } from "@/lib/api/types";
import { landOf, type LandTheme } from "@/lib/customize";
import { Character } from "../character/Character";
import { Building } from "./Building";
import { colorFor } from "./palette";
import { Tree } from "./Tree";

const CX = 180;
const CY = 196;
const RX = 168;
const RY = 98;
const STEP_X = 16;
const STEP_Y = 9.5;
const PETALS = ["#FF9EBB", "#CFC2FF", "#FFC9A9", "#BFE6FF", "#FFE28A"];
const RIM_ANGLES = [198, 222, 250, 290, 318, 342];

interface Props {
  village: Village;
  /** 미리보기(온보딩)에서는 고르는 중인 값으로 덮어쓴다 */
  theme?: LandTheme;
  me?: { characterId: string | null; outfitId: string | null } | null;
  villageName?: string;
  onSelectGoal?: (id: number) => void;
  onSelectRing?: (quarterId: number) => void;
  onOpenMailbox?: () => void;
}

/**
 * 하늘에 뜬 그루터기 섬 = 내 마을.
 * 바깥 나이테 = 지난 분기(누르면 앨범), 가운데 땅 = 이번 분기 건물, 앞마당에 내 캐릭터.
 */
export function VillageScene({ village, theme, me, villageName, onSelectGoal, onSelectRing, onOpenMailbox }: Props) {
  const uid = useId().replace(/:/g, "");
  const t = theme ?? landOf(null);
  const n = village.rings.length;
  const groundRx = RX - STEP_X * n;
  const groundRy = RY - STEP_Y * n;
  const goals = village.goals;
  const gap = goals.length > 4 ? 44 : 54;
  const positions = goals.map((g, i) => ({
    goal: g,
    color: colorFor(g.id),
    x: CX + (i - (goals.length - 1) / 2) * gap,
    baseY: CY + (i % 2 === 0 ? 26 : 16),
  }));
  const drawOrder = [...positions].sort((a, b) => a.baseY - b.baseY);
  const link = (fn?: () => void) =>
    fn
      ? { role: "link" as const, tabIndex: 0, onClick: fn, onKeyDown: (e: React.KeyboardEvent) => e.key === "Enter" && fn(), style: { cursor: "pointer", outline: "none" } }
      : {};

  return (
    <svg viewBox="0 0 360 350" className="w-full h-auto select-none" role="img" aria-label={`${villageName ?? "내 마을"}: 건물 ${goals.length}채, 정원 꽃 ${village.flowers.length}송이`}>
      <defs>
        <linearGradient id={`sky${uid}`} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor={t.sky[0]} />
          <stop offset="1" stopColor={t.sky[1]} />
        </linearGradient>
      </defs>
      <rect x={0} y={0} width={360} height={350} rx={28} fill={`url(#sky${uid})`} />

      {/* 멀리 떠 있는 작은 섬 */}
      <g opacity={0.75} aria-hidden="true">
        <g transform="translate(46 74)">
          <path d="M-18 0 q18 6 36 0 l-10 14 q-8 4 -16 0z" fill={t.bark} />
          <ellipse cx={0} cy={0} rx={18} ry={5} fill={t.ground} stroke={t.groundStroke} />
          <Tree kind={t.trees[0]} x={-5} y={1} s={0.55} />
          <Tree kind={t.trees[1]} x={6} y={1} s={0.45} />
        </g>
        <g transform="translate(318 50)">
          <path d="M-13 0 q13 5 26 0 l-7 10 q-6 3 -12 0z" fill={t.bark} />
          <ellipse cx={0} cy={0} rx={13} ry={4} fill={t.ground} stroke={t.groundStroke} />
          <Tree kind={t.trees[2]} x={2} y={1} s={0.4} />
        </g>
      </g>

      {/* 구름 */}
      <g className="anim-drift" opacity={0.95} aria-hidden="true">
        <path d="M112 42 a11 11 0 0 1 20 -5 a9 9 0 0 1 16 4 a8 8 0 0 1 -2 16 h-32 a7.5 7.5 0 0 1 -2 -15z" fill="#fff" />
      </g>
      <g className="anim-drift" style={{ animationDelay: "-3s" }} opacity={0.85} aria-hidden="true">
        <path d="M232 76 a9 9 0 0 1 16 -4 a8 8 0 0 1 14 3 a7 7 0 0 1 -2 13 h-26 a6.5 6.5 0 0 1 -2 -12z" fill="#fff" />
      </g>

      {/* 그루터기 옆면 */}
      <ellipse cx={CX} cy={CY + 26} rx={RX} ry={RY} fill={t.bark} />
      <rect x={CX - RX} y={CY} width={RX * 2} height={26} fill={t.bark} />
      {[-140, -105, -70, -35, 0, 35, 70, 105, 140].map((dx) => {
        const rim = RY * Math.sqrt(1 - (dx / RX) ** 2);
        return <line key={dx} x1={CX + dx} y1={CY + rim + 5} x2={CX + dx} y2={CY + rim + 22} stroke={t.barkLine} strokeWidth={2} strokeLinecap="round" opacity={0.45} />;
      })}
      <path d={`M${CX - 150} ${CY + 60} q-14 10 -6 24`} stroke="#6FCB9F" strokeWidth={2} fill="none" />
      <ellipse cx={CX - 156} cy={CY + 84} rx={4} ry={2.4} fill="#6FCB9F" transform={`rotate(-30 ${CX - 156} ${CY + 84})`} />
      <text x={CX} y={CY + RY + 19} textAnchor="middle" fontSize={10.5} fill="#FFF3D6" fontFamily="var(--font-display)">
        {villageName ?? village.quarter.label}
      </text>

      {/* 섬 아래 구름 */}
      <g fill="#fff" opacity={0.95} aria-hidden="true">
        <circle cx={60} cy={330} r={16} />
        <circle cx={84} cy={336} r={14} />
        <circle cx={286} cy={334} r={15} />
        <circle cx={308} cy={328} r={18} />
        <circle cx={332} cy={338} r={12} />
      </g>

      {/* 나이테: 지난 분기 */}
      {village.rings.map((r, i) => {
        const rx = RX - STEP_X * i;
        const ry = RY - STEP_Y * i;
        return (
          <g key={r.quarterId} aria-label={`${r.label} 나이테, 완공 ${r.completedCount}채. 앨범 열기`} {...link(onSelectRing && (() => onSelectRing(r.quarterId)))}>
            <ellipse cx={CX} cy={CY} rx={rx} ry={ry} fill={t.ring[i % 2]} stroke={t.ringStroke} strokeWidth={1.6} />
            <text x={CX} y={CY + ry - 2.5} textAnchor="middle" fontSize={7.5} fill={t.ringText} fontFamily="var(--font-display)">
              {r.label.split(" ").at(-1)}
            </text>
          </g>
        );
      })}

      {/* 가장자리 나무 */}
      <g aria-hidden="true">
        {RIM_ANGLES.map((deg, i) => {
          const a = (deg * Math.PI) / 180;
          return <Tree key={deg} kind={t.trees[i % t.trees.length]} x={CX + Math.cos(a) * (RX - 10)} y={CY + Math.sin(a) * (RY - 6)} s={0.9} />;
        })}
      </g>

      {/* 이번 분기 땅 */}
      <ellipse cx={CX} cy={CY} rx={groundRx} ry={groundRy} fill={t.ground} stroke={t.groundStroke} strokeWidth={2} />
      <ellipse cx={CX - 20} cy={CY - 12} rx={groundRx * 0.6} ry={groundRy * 0.45} fill={t.groundHi} />

      {/* 돌길 */}
      <g fill={t.path} stroke={t.groundStroke} strokeWidth={0.6} aria-hidden="true">
        {[[CX - 6, CY + 60], [CX - 22, CY + 58], [CX - 40, CY + 54], [CX - 60, CY + 49], [CX + 14, CY + 60], [CX + 34, CY + 57]].map(([x, y]) => (
          <ellipse key={`${x}-${y}`} cx={x} cy={y} rx={6} ry={2.6} />
        ))}
      </g>

      {goals.length === 0 && (
        <text x={CX} y={CY + 2} textAnchor="middle" fontSize={11} fill="#4A3651" fontFamily="var(--font-display)">
          목표를 등록하면 부지가 생겨요
        </text>
      )}

      {/* 정원 */}
      <g aria-hidden="true">
        <ellipse cx={318} cy={CY + 36} rx={24} ry={10} fill={t.groundHi} stroke={t.groundStroke} strokeWidth={1.2} />
        <path d={`M296 ${CY + 36} v-4 M340 ${CY + 36} v-4 M296 ${CY + 33} q22 6 44 0`} stroke="#B98A5A" strokeWidth={1.2} fill="none" />
        {village.flowers.slice(0, 8).map((f, i) => {
          const fx = 302 + (i % 4) * 11;
          const fy = CY + 32 + Math.floor(i / 4) * 8;
          const c = PETALS[i % PETALS.length];
          return (
            <g key={f.id} className="anim-pop" style={{ animationDelay: `${i * 80}ms` }}>
              <line x1={fx} y1={fy} x2={fx} y2={fy - 7} stroke="#4FAE8A" strokeWidth={1.1} />
              {[0, 72, 144, 216, 288].map((deg) => (
                <circle key={deg} cx={fx + Math.cos((deg * Math.PI) / 180) * 2.6} cy={fy - 8 + Math.sin((deg * Math.PI) / 180) * 2.6} r={2} fill={c} />
              ))}
              <circle cx={fx} cy={fy - 8} r={1.4} fill="#FFE28A" />
            </g>
          );
        })}
        <text x={318} y={CY + 57} textAnchor="middle" fontSize={8} fill={t.ringText} fontFamily="var(--font-display)">
          정원 {village.flowers.length}
        </text>
      </g>

      {/* 우체통 */}
      <g aria-label={`우체통, 새 소식 ${village.mailboxCount}개`} {...link(onOpenMailbox)}>
        <rect x={38} y={CY + 22} width={4} height={22} fill="#9A6A40" />
        <rect x={26} y={CY + 6} width={28} height={18} rx={8} fill="#FF8FB1" stroke="#4A3651" strokeWidth={1} />
        <rect x={30} y={CY + 13} width={14} height={3} rx={1.5} fill="#4A3651" opacity={0.6} />
        <rect x={52} y={CY + 2} width={2} height={10} fill="#4A3651" />
        <rect x={52} y={CY + 2} width={8} height={5} rx={1} fill="#FFE28A" stroke="#4A3651" strokeWidth={0.6} />
        {village.mailboxCount > 0 && (
          <g className="anim-pop">
            <circle cx={26} cy={CY + 6} r={7} fill="#4A3651" />
            <text x={26} y={CY + 9} textAnchor="middle" fontSize={8.5} fill="#fff" fontFamily="var(--font-display)">
              {village.mailboxCount}
            </text>
          </g>
        )}
      </g>

      {/* 건물 */}
      {drawOrder.map((p) => (
        <Building key={p.goal.id} goal={p.goal} x={p.x} baseY={p.baseY} color={p.color} onSelect={onSelectGoal && (() => onSelectGoal(p.goal.id))} />
      ))}

      {/* 앞마당의 나 */}
      {me && <Character kind={me.characterId} outfitId={me.outfitId} x={CX + 2} y={CY + 64} scale={1.25} active />}
    </svg>
  );
}
