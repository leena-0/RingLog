"use client";

import Link from "next/link";
import { useRouter, useParams } from "next/navigation";
import { useState } from "react";
import { DeleteGoalConfirm } from "@/components/goals/DeleteGoal";
import { FloorProgress } from "@/components/ui/FloorProgress";
import { Pill } from "@/components/ui/Pill";
import { Empty, ErrorBox, Loading } from "@/components/ui/States";
import { TopBar } from "@/components/ui/TopBar";
import { PaintedFace } from "@/components/village/ArtSprite";
import { BUILDING_SCALE, PaintedBuilding, buildingHeight } from "@/components/village/PaintedBuilding";
import type { Goal } from "@/lib/api/types";
import { shortDate, percent } from "@/lib/format";
import { useCompleteGoal, useDeleteGoal, useGoal, useMe } from "@/lib/hooks/queries";

export default function GoalDetailPage() {
  const router = useRouter();
  const id = Number(useParams<{ id: string }>()?.id);
  const me = useMe();
  const { data: g, isPending, error } = useGoal(id);
  const complete = useCompleteGoal();
  const remove = useDeleteGoal();
  const [confirming, setConfirming] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [showAll, setShowAll] = useState(false);
  const [tab, setTab] = useState<DetailTab>("journal");

  if (isPending) return <Loading />;
  if (error || !g) return <ErrorBox error={error} />;

  const done = g.stage === "completed";
  const myDays = g.members.find((m) => m.userId === me.data?.id)?.workDays ?? 0;
  const links = showAll ? g.myLinks : g.myLinks.slice(0, 6);
  const floorsDoneOn = (date: string) => g.floorCompletedOn.filter((f) => f.date === date).map((f) => f.floor);
  const byDate = links.reduce<Record<string, typeof links>>((acc, l) => ((acc[l.date] ??= []).push(l), acc), {});

  const tabs: { id: DetailTab; label: string; count?: number }[] = [
    { id: "journal", label: "작업 일지", count: g.myLinks.length },
    { id: "criteria", label: "완료 기준" },
    ...(g.isShared ? [{ id: "members" as const, label: "함께 짓는 사람", count: g.members.length }] : []),
  ];
  const stats = [
    { label: "건물", value: done ? "완공" : g.stage === "lot" ? "부지" : `${g.floors}층` },
    { label: `작업일${g.isShared ? " 합계" : ""}`, value: `${g.workDays}일` },
    { label: "크레인", value: done ? "철수" : g.craneActive ? "가동 중" : "멈춤", live: !done && g.craneActive },
    { label: "마지막 작업", value: g.lastWorkDate ? shortDate(g.lastWorkDate) : "-" },
  ];

  return (
    <main>
      <TopBar title={g.title} back="/goals" sub={<>회사 목표 / {g.companyGoalTitle}</>} />
      <div className="flex flex-col gap-5 px-5 lg:px-0">
        {/* 히어로: 건물 그림 + 지금 상태 + 다음 층 진행 + 할 일 버튼 */}
        <section aria-label="건물 현황" className="goal-hero">
          <GoalBuilding goal={g} />
          <div className="flex min-w-0 flex-col justify-center gap-4">
            <div className="flex flex-wrap items-center gap-2">
              <Pill tone={done ? "mint" : g.stage === "lot" ? "gray" : "lemon"}>{done ? "완공" : g.stage === "lot" ? "착공 전" : "공사 중"}</Pill>
              {g.isShared && <Pill tone="sky">함께 짓는 건물</Pill>}
            </div>
            {done ? (
              <p className="text-[15px] leading-relaxed text-[#5d4a38]">완료 기준을 채워 건물을 완공했어요. 창문에 불이 켜졌어요 ✨</p>
            ) : (
              <div className="max-w-xl">
                <div className="flex items-baseline justify-between gap-3">
                  <p className="text-[15px] font-bold text-[#3b3226]">{g.floors + 1}층 올리는 중</p>
                  <p className="text-[13px] text-ink-soft">작업일 <strong className="text-[#3b3226]">{g.nextFloorIn}일</strong> 남음</p>
                </div>
                <div className="mt-2.5"><FloorProgress workDays={g.workDays} /></div>
                <p className="mt-2 text-xs text-ink-soft">확정된 일지가 있는 날 하루 = 작업일 1일 · 5일마다 1층</p>
              </div>
            )}
            {/* 오른쪽 끝에 같은 크기로: 목표 삭제, 목표 수정, 그다음(맨 오른쪽) 완료 신고. 확인 상자가 열리면 그것만 보인다 */}
            {deleting ? (
              <DeleteGoalConfirm
                shared={g.isShared}
                pending={remove.isPending}
                error={remove.error}
                onCancel={() => setDeleting(false)}
                onDelete={() => remove.mutate(g.id, { onSuccess: () => router.replace("/goals") })}
              />
            ) : (
              <div className="flex flex-wrap justify-end gap-2">
                {g.editable && !confirming && g.createdById === me.data?.id && (
                  <button type="button" className="candy candy-danger w-36" onClick={() => setDeleting(true)}>
                    <svg aria-hidden="true" viewBox="0 0 24 24" className="size-4" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="M4 7h16M10 11v6M14 11v6M6 7l1 13h10l1-13M9 7V4h6v3" /></svg>
                    목표 삭제
                  </button>
                )}
                {g.editable && !confirming && (
                  <Link href={`/goals/${g.id}/edit`} className="candy candy-white w-36">
                    <svg aria-hidden="true" viewBox="0 0 24 24" className="size-4" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="M4 20h4L19 9l-4-4L4 16z" /><path d="M13.5 6.5l4 4" /></svg>
                    목표 수정
                  </Link>
                )}
                {!done && <CompleteBox confirming={confirming} setConfirming={setConfirming} pending={complete.isPending} onComplete={() => complete.mutate(g.id, { onSuccess: () => router.replace("/") })} />}
              </div>
            )}
          </div>
        </section>

        <dl className="grid grid-cols-2 gap-3 sm:grid-cols-4">
          {stats.map((st) => (
            <div key={st.label} className="goal-stat">
              <dt className="text-xs font-semibold text-ink-soft">{st.label}</dt>
              <dd className="mt-1.5 flex items-center gap-1.5 text-[20px] font-extrabold tracking-tight text-[#3b3226]">
                {st.live && <span aria-hidden="true" className="size-2 animate-pulse rounded-full bg-[var(--color-leaf-deep)]" />}
                {st.value}
              </dd>
            </div>
          ))}
        </dl>

        <section className="ring-card p-5 sm:p-6">
          <div className="ring-tabs" role="tablist" aria-label="목표 세부 정보">
            {tabs.map((t) => (
              <button key={t.id} type="button" role="tab" id={`goal-tab-${t.id}`} aria-selected={tab === t.id} aria-controls="goal-panel" className="ring-tab" onClick={() => setTab(t.id)}>
                {t.label}{t.count !== undefined && <span className="ml-1.5 tabular-nums opacity-70">{t.count}</span>}
              </button>
            ))}
          </div>
          <div id="goal-panel" role="tabpanel" aria-labelledby={`goal-tab-${tab}`} className="mt-5">
            {tab === "journal" && <>
              <div className="flex items-end justify-between gap-3"><h2 className="detail-section-title">이 건물을 올린 내 일지</h2><span className="text-sm text-ink-soft">내 작업일 {myDays}일</span></div>
              {g.myLinks.length === 0 && <Empty>아직 연결된 일지가 없어요. Slack 일지 채널에 평소처럼 써 주세요.</Empty>}
              <ol className="ml-1 mt-2 border-l border-[var(--color-leaf-line)]">
                {Object.entries(byDate).map(([date, items]) => (
                  <li key={date} className="relative border-b border-[#ece6d8] py-5 pl-6 last:border-0">
                    <span className="absolute -left-[5px] top-7 size-[9px] rounded-full border-2 border-[var(--color-leaf-deep)] bg-[#f7f5ef]" aria-hidden="true" />
                    <div className="flex flex-wrap items-center justify-between gap-2"><time className="text-sm font-bold">{shortDate(date)}</time>{floorsDoneOn(date).length > 0 && <Pill tone="mint">🎉 {floorsDoneOn(date).join("·")}층 완성{g.isShared ? " · 함께" : ""}</Pill>}</div>
                    <ul className="mt-3 space-y-3">{items.map((l) => <li key={l.linkId} className="text-[14px] leading-relaxed"><p>{l.parentText && <span className="text-ink-soft">{l.parentText} › </span>}{l.text}</p><p className="mt-1 text-xs text-ink-soft">확신 {percent(l.confidence)}{l.slackPermalink && <a href={l.slackPermalink} target="_blank" rel="noreferrer" className="detail-action ml-3">Slack 원문 ↗</a>}</p></li>)}</ul>
                  </li>
                ))}
              </ol>
              {g.myLinks.length > 6 && <div className="mt-4 flex justify-end"><button type="button" className="candy candy-white" onClick={() => setShowAll((v) => !v)}>{showAll ? "접기 ↑" : `일지 ${g.myLinks.length}개 모두 보기 ↓`}</button></div>}
            </>}
            {tab === "criteria" && <>
              <h2 className="detail-section-title">완료 기준</h2>
              <p className="mt-3 rounded-2xl border border-[var(--color-leaf-line)] bg-[var(--color-leaf-soft)] p-4 text-[15px] leading-7">{g.doneCriteria}</p>
              {!done && <p className="mt-3 text-xs leading-relaxed text-ink-soft">완료 기준을 채웠다면 위의 ‘완료 신고’로 건물을 완공할 수 있어요.</p>}
            </>}
            {tab === "members" && <>
              <h2 className="detail-section-title">함께 짓는 사람</h2>
              <ul className="mt-3 grid gap-2 sm:grid-cols-2">{g.members.map((m) => <li key={m.userId} className="flex items-center gap-3 rounded-2xl border border-[#ece6d8] bg-[#fffdf8] px-3 py-2.5"><PaintedFace person={m.personId} kind={m.characterId} outfitId={m.outfitId} size={36} /><span className="min-w-0 flex-1 truncate text-sm font-semibold">{m.name}{m.userId === me.data?.id ? " (나)" : ""}</span><span className="text-xs text-ink-soft">{m.workDays}일</span></li>)}</ul>
              <p className="mt-3 text-xs leading-relaxed text-ink-soft">층수는 모두의 작업일을 합쳐 계산해요. 일지에는 내 기록만 보여요.</p>
            </>}
          </div>
        </section>
      </div>
    </main>
  );
}

type DetailTab = "journal" | "criteria" | "members";

/** 마을과 같은 그림 건물. 참여자는 건물 앞에 서 있고, 공사 중이면 크레인이 함께 그려진다 */
function GoalBuilding({ goal }: { goal: Goal }) {
  const top = buildingHeight(goal) + 40 * BUILDING_SCALE; // 크레인·공사 중단 표시까지
  const bottom = 60; // 건물 앞 참여자
  return (
    <div className="painted-detail flex h-56 items-end justify-center overflow-hidden rounded-2xl bg-[linear-gradient(180deg,#e4f1fa,var(--color-leaf-soft))] px-2 pt-3" aria-hidden="true" inert>
      <svg viewBox={`-100 ${-top} 300 ${top + bottom}`} preserveAspectRatio="xMidYMax meet" className="block h-full w-full">
        <ellipse cx={20} cy={8} rx={120} ry={18} fill="#dde7d0" />
        <PaintedBuilding goal={goal} x={0} y={0} onHover={() => {}} />
      </svg>
    </div>
  );
}

function CompleteBox({ confirming, setConfirming, pending, onComplete }: { confirming: boolean; setConfirming: (v: boolean) => void; pending: boolean; onComplete: () => void }) {
  return confirming ? <div className="w-full rounded-2xl border border-[var(--color-leaf-line)] bg-[var(--color-leaf-soft)] p-4"><p className="font-bold">완료 기준을 채웠나요?</p><p className="mt-1 text-sm text-ink-soft">완공하면 크레인이 철수하고 창문에 불이 켜져요.</p><div className="mt-4 flex gap-2"><button type="button" className="candy candy-white flex-1" onClick={() => setConfirming(false)}>아직이요</button><button type="button" className="candy candy-mint flex-1" disabled={pending} onClick={onComplete}>완공하기</button></div></div> : <button type="button" className="candy candy-mint w-36" onClick={() => setConfirming(true)}><svg aria-hidden="true" viewBox="0 0 24 24" className="size-4" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round"><path d="M5 12.5l4.5 4.5L19 7.5" /></svg>완료 신고</button>;
}
