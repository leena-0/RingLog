"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import type { Goal } from "@/lib/api/types";
import { Pill } from "@/components/ui/Pill";
import { Empty, ErrorBox, Loading } from "@/components/ui/States";
import { TopBar } from "@/components/ui/TopBar";
import { PaintedBuilding, buildingHeight } from "@/components/village/PaintedBuilding";
import { shortDate } from "@/lib/format";
import { useAlbum } from "@/lib/hooks/queries";

/** 앨범 카드의 건물 그림. 마을에서 쓰는 그림을 그대로 한 채만 그린다 (이름표·툴팁 없음) */
function BuildingSnapshot({ goal }: { goal: Goal }) {
  const top = Math.max(buildingHeight(goal), 90) + 16;
  const constructing = goal.stage === "frame" || goal.stage === "building";
  const x = constructing ? 100 : 120; // 크레인이 오른쪽으로 뻗어서 건물을 왼쪽으로 조금 민다
  return (
    <svg viewBox={`0 ${-top} 240 ${top + 46}`} className="h-full w-full" aria-hidden="true">
      <PaintedBuilding goal={{ ...goal, members: [] }} x={x} y={0} onHover={() => {}} />
    </svg>
  );
}

/** 앨범 표지의 나이테: Ringtopia 아이콘(public/ringtopia-icon-cream.svg)과 같은 새싹 달린 나이테. 가운데에 분기 이름 */
function AlbumRing({ label }: { label: string }) {
  return (
    <svg viewBox="58 40 396 440" className="album-ring" aria-hidden="true">
      <circle cx="256" cy="274" r="182" fill="#ffe9bf" stroke="#955422" strokeWidth="23" />
      <circle cx="256" cy="274" r="151" fill="none" stroke="#fff8e7" strokeWidth="14" />
      <circle cx="256" cy="274" r="107" fill="#edba74" stroke="#955422" strokeWidth="12" />
      <circle cx="256" cy="274" r="74" fill="none" stroke="#9a5d2b" strokeWidth="12" />
      <path d="M256 88c-26-34-70-30-75-4-5 28 35 44 75 56 40-12 80-28 75-56-5-26-49-30-75 4Z" fill="#9cac58" stroke="#6e6832" strokeWidth="10" />
      <path d="M256 140v-51" stroke="#6e6832" strokeWidth="11" strokeLinecap="round" />
      <circle cx="256" cy="274" r="52" fill="#fff8e7" stroke="#9a5d2b" strokeWidth="8" />
      <text x="256" y="274" textAnchor="middle" dominantBaseline="central" fontSize="44" fontWeight="800" fill="#6b4a2a" style={{ fontFamily: "var(--font-display)" }}>{label}</text>
    </svg>
  );
}

export default function AlbumPage() {
  const qid = Number(useParams<{ quarterId: string }>()?.quarterId);
  const { data, isPending, error } = useAlbum(qid);
  if (isPending) return <Loading label="앨범 펼치는 중" />;
  if (error || !data) return <ErrorBox error={error} />;
  const total = data.goals.reduce((s, g) => s + g.workDays, 0);
  const completed = data.goals.filter((g) => g.stage === "completed").length;
  const floors = data.goals.reduce((s, g) => s + g.floors, 0);
  const stats = [
    { label: "지은 건물", value: `${data.goals.length}채` },
    { label: "완공", value: `${completed}채` },
    { label: "쌓은 층", value: `${floors}층` },
    { label: "작업일", value: `${total}일` },
  ];
  return (
    <main>
      <TopBar title={`${data.quarter.label} 앨범`} back="/" sub="나이테 한 겹에 담긴 지난 분기" />
      <div className="flex flex-col gap-6 px-5 lg:max-w-4xl lg:px-0">
        {/* 나이테 표지: 분기 이름을 새긴 나이테 + 그 분기 숫자 */}
        <section className="album-cover">
          <AlbumRing label={data.quarter.label.split(" ")[1] ?? data.quarter.label} />
          <div className="min-w-0">
            <p className="detail-kicker">GROWTH RING</p>
            <h2 className="mt-1 font-[family-name:var(--font-display)] text-[20px] font-bold tracking-tight lg:text-[22px]">
              {data.quarter.label}의 나이테
            </h2>
            <p className="mt-0.5 text-[13px] text-ink-soft">{shortDate(data.quarter.startDate)} ~ {shortDate(data.quarter.endDate)}</p>
          </div>
          <dl className="album-stats grid grid-cols-2 gap-2 sm:grid-cols-4">
            {stats.map((s) => (
              <div key={s.label} className="album-stat">
                <dt className="text-[12px] text-ink-soft">{s.label}</dt>
                <dd className="font-[family-name:var(--font-display)] text-[20px] font-bold">{s.value}</dd>
              </div>
            ))}
          </dl>
        </section>

        <section>
          <div className="flex items-end justify-between border-b border-[#d9d9ca] pb-3">
            <div><p className="detail-kicker">BUILDINGS</p><h2 className="detail-section-title mt-1">그때 지은 건물</h2></div>
            <p className="text-[13px] text-ink-soft">눌러서 그때 일지를 다시 볼 수 있어요</p>
          </div>
          {data.goals.length === 0 && <div className="mt-4"><Empty>이 분기에는 내 건물이 없었어요</Empty></div>}
          <ul className="mt-4 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {data.goals.map((g) => (
              <li key={g.id}>
                <Link href={`/goals/${g.id}`} className="album-card group">
                  <div className="album-card-art"><BuildingSnapshot goal={g} /></div>
                  <div className="p-4 pt-3">
                    <div className="flex flex-wrap items-center gap-1.5">
                      <Pill tone={g.stage === "completed" ? "mint" : "gray"}>{g.stage === "completed" ? "완공" : g.stage === "lot" ? "부지" : "공사 중 멈춤"}</Pill>
                      {g.isShared && <Pill tone="lavender">공동 {g.members.length}명</Pill>}
                    </div>
                    <p className="mt-2 text-[16px] font-semibold leading-snug">{g.title}</p>
                    {g.companyGoalTitle && <p className="mt-0.5 truncate text-[12px] text-ink-soft">상위 목표 · {g.companyGoalTitle}</p>}
                    <p className="mt-2 text-[13px] text-ink-soft">
                      {g.floors}층 · 작업일 {g.workDays}일{g.lastWorkDate ? ` · 마지막 ${shortDate(g.lastWorkDate)}` : ""}
                    </p>
                  </div>
                </Link>
              </li>
            ))}
          </ul>
        </section>

        {data.flowers.length > 0 && (
          <section>
            <div className="border-b border-[#d9d9ca] pb-3"><p className="detail-kicker">FLOWERS</p><h2 className="detail-section-title mt-1">그때 핀 꽃 <span className="text-[var(--color-pink-deep)]">{data.flowers.length}</span></h2></div>
            <ul className="mt-4 grid gap-3 sm:grid-cols-2">
              {data.flowers.map((f) => (
                <li key={f.id} className="ring-card p-4">
                  <p className="text-[12px] text-ink-soft">✿ {shortDate(f.date)} · 내 해결 경험이 도움이 됐어요</p>
                  <p className="mt-1 font-semibold leading-snug">{f.topic}</p>
                  <p className="mt-1.5 text-[13px] leading-snug text-ink-soft"><span className="font-semibold">[해결]</span> {f.solution}</p>
                </li>
              ))}
            </ul>
          </section>
        )}
      </div>
    </main>
  );
}
