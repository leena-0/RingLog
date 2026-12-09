"use client";

import Link from "next/link";
import { useRouter, useParams } from "next/navigation";
import { useState } from "react";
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

  if (isPending) return <Loading />;
  if (error || !g) return <ErrorBox error={error} />;

  const done = g.stage === "completed";
  const myDays = g.members.find((m) => m.userId === me.data?.id)?.workDays ?? 0;
  const links = showAll ? g.myLinks : g.myLinks.slice(0, 6);
  const floorsDoneOn = (date: string) => g.floorCompletedOn.filter((f) => f.date === date).map((f) => f.floor);
  const byDate = links.reduce<Record<string, typeof links>>((acc, l) => ((acc[l.date] ??= []).push(l), acc), {});

  return (
    <main>
      <TopBar title={g.title} back="/goals" sub={<>회사 목표 / {g.companyGoalTitle}</>} />
      <div className="px-5 lg:px-0">
        <section aria-label="건물 현황" className="grid gap-5 border-b border-[#d9d9ca] pb-7 md:grid-cols-[230px_1fr] md:items-center">
          <GoalBuilding goal={g} />
          <div>
            <p className="detail-kicker">BUILDING PROGRESS</p>
            <dl className="mt-3 grid grid-cols-2 gap-x-5 gap-y-4 sm:grid-cols-4">
              <div><dt className="text-xs text-ink-soft">건물</dt><dd className="mt-1 text-xl font-bold">{done ? "완공" : g.stage === "lot" ? "부지" : `${g.floors}층`}</dd></div>
              <div><dt className="text-xs text-ink-soft">작업일{g.isShared ? " 합계" : ""}</dt><dd className="mt-1 text-xl font-bold">{g.workDays}일</dd></div>
              <div><dt className="text-xs text-ink-soft">크레인</dt><dd className="mt-1 text-base font-semibold">{done ? "철수" : g.craneActive ? "가동 중" : "멈춤"}</dd></div>
              <div><dt className="text-xs text-ink-soft">마지막 작업</dt><dd className="mt-1 text-base font-semibold">{g.lastWorkDate ? shortDate(g.lastWorkDate) : "-"}</dd></div>
            </dl>
            {!done && <div className="mt-6 max-w-xl"><div className="flex justify-between text-sm"><strong>다음 층까지</strong><span className="text-ink-soft">작업일 {g.nextFloorIn}일 남음</span></div><div className="mt-2"><FloorProgress workDays={g.workDays} /></div><p className="mt-2 text-xs text-ink-soft">확정된 일지가 있는 날 하루 = 작업일 1일 · 5일마다 1층</p></div>}
          </div>
        </section>
        <div className="mt-8 grid gap-10 lg:grid-cols-[minmax(0,1fr)_290px] lg:gap-14">
          <section aria-labelledby="links-title" className="min-w-0">
            <div className="flex items-end justify-between gap-3 border-b border-[#d9d9ca] pb-3"><div><p className="detail-kicker">WORK JOURNAL</p><h2 id="links-title" className="detail-section-title mt-1">이 건물을 올린 내 일지</h2></div><span className="text-sm text-ink-soft">내 작업일 {myDays}일</span></div>
            {g.myLinks.length === 0 && <Empty>아직 연결된 일지가 없어요. Slack 일지 채널에 평소처럼 써 주세요.</Empty>}
            <ol className="ml-1 border-l border-[var(--color-leaf-line)]">
              {Object.entries(byDate).map(([date, items]) => (
                <li key={date} className="relative border-b border-[#e2e2d7] py-5 pl-6 last:border-0">
                  <span className="absolute -left-[5px] top-7 size-[9px] rounded-full border-2 border-[var(--color-leaf-deep)] bg-[#f7f5ef]" aria-hidden="true" />
                  <div className="flex flex-wrap items-center justify-between gap-2"><time className="text-sm font-bold">{shortDate(date)}</time>{floorsDoneOn(date).length > 0 && <Pill tone="mint">🎉 {floorsDoneOn(date).join("·")}층 완성{g.isShared ? " · 함께" : ""}</Pill>}</div>
                  <ul className="mt-3 space-y-3">{items.map((l) => <li key={l.linkId} className="text-[14px] leading-relaxed"><p>{l.parentText && <span className="text-ink-soft">{l.parentText} › </span>}{l.text}</p><p className="mt-1 text-xs text-ink-soft">확신 {percent(l.confidence)}{l.slackPermalink && <a href={l.slackPermalink} target="_blank" rel="noreferrer" className="detail-action ml-3">Slack 원문 ↗</a>}</p></li>)}</ul>
                </li>
              ))}
            </ol>
            {g.myLinks.length > 6 && <button type="button" className="detail-action mt-5" onClick={() => setShowAll((v) => !v)}>{showAll ? "접기 ↑" : `일지 ${g.myLinks.length}개 모두 보기 ↓`}</button>}
          </section>
          <aside className="min-w-0 space-y-7 lg:border-l lg:border-[#d9d9ca] lg:pl-7">
            <section><p className="detail-kicker">DONE WHEN</p><h2 className="detail-section-title mt-1">완료 기준</h2><p className="mt-3 text-sm leading-7">{g.doneCriteria}</p></section>
            {g.isShared && <section className="detail-rule pt-6"><h2 className="detail-section-title">함께 짓는 사람</h2><ul className="mt-3 space-y-3">{g.members.map((m) => <li key={m.userId} className="flex items-center gap-2"><PaintedFace person={m.personId} kind={m.characterId} outfitId={m.outfitId} size={36} /><span className="min-w-0 flex-1 truncate text-sm">{m.name}{m.userId === me.data?.id ? " (나)" : ""}</span><span className="text-xs text-ink-soft">{m.workDays}일</span></li>)}</ul><p className="mt-3 text-xs leading-relaxed text-ink-soft">층수는 모두의 작업일을 합쳐 계산해요. 일지에는 내 기록만 보여요.</p></section>}
            {!done && <section className="detail-rule pt-6"><p className="mb-3 text-xs leading-relaxed text-ink-soft">완료 기준을 채웠다면 건물을 완공할 수 있어요.</p><CompleteBox confirming={confirming} setConfirming={setConfirming} pending={complete.isPending} onComplete={() => complete.mutate(g.id, { onSuccess: () => router.replace("/") })} /></section>}
            {g.editable && (
              <section className="detail-rule pt-6" aria-label="목표 관리">
                <Link href={`/goals/${g.id}/edit`} className="candy candy-white w-full">목표 수정</Link>
                {g.createdById === me.data?.id && (
                  <DeleteBox
                    shared={g.isShared}
                    deleting={deleting}
                    setDeleting={setDeleting}
                    pending={remove.isPending}
                    error={remove.error}
                    onDelete={() => remove.mutate(g.id, { onSuccess: () => router.replace("/goals") })}
                  />
                )}
              </section>
            )}
          </aside>
        </div>
      </div>
    </main>
  );
}

/** 마을과 같은 그림 건물. 참여자는 건물 앞에 서 있고, 공사 중이면 크레인이 함께 그려진다 */
function GoalBuilding({ goal }: { goal: Goal }) {
  const top = buildingHeight(goal) + 40 * BUILDING_SCALE; // 크레인·공사 중단 표시까지
  const bottom = 60; // 건물 앞 참여자
  return (
    <div className="painted-detail flex h-56 items-end justify-center overflow-hidden rounded-2xl bg-[var(--color-leaf-soft)] px-2 pt-3" aria-hidden="true" inert>
      <svg viewBox={`-100 ${-top} 300 ${top + bottom}`} preserveAspectRatio="xMidYMax meet" className="block h-full w-full">
        <ellipse cx={20} cy={8} rx={120} ry={18} fill="#dde7d0" />
        <PaintedBuilding goal={goal} x={0} y={0} onHover={() => {}} />
      </svg>
    </div>
  );
}
        
function DeleteBox({ shared, deleting, setDeleting, pending, error, onDelete }: { shared: boolean; deleting: boolean; setDeleting: (v: boolean) => void; pending: boolean; error: unknown; onDelete: () => void }) {
  if (!deleting) return <button type="button" className="detail-action mt-4 block text-sm text-[#a2574a]" onClick={() => setDeleting(true)}>목표 삭제</button>;
  return (
    <div role="alertdialog" aria-labelledby="delete-title" className="mt-4 rounded-xl border border-[#e5c3bb] bg-[#fbefec] p-4">
      <p id="delete-title" className="font-bold">이 목표를 지울까요?</p>
      <p className="mt-1 text-sm leading-relaxed text-ink-soft">
        건물과 층수가 사라져요. 일지는 남고 이 목표와의 연결만 지워져요.{shared ? " 함께 짓는 동료의 마을에서도 사라져요." : ""} 되돌릴 수 없어요.
      </p>
      {error ? <p role="alert" className="mt-2 text-sm text-[#a2574a]">{error instanceof Error ? error.message : "지우지 못했어요"}</p> : null}
      <div className="mt-4 flex gap-2">
        <button type="button" className="candy candy-white flex-1" onClick={() => setDeleting(false)}>취소</button>
        <button type="button" className="candy flex-1 !bg-[#c96b5c] !text-white" disabled={pending} onClick={onDelete}>{pending ? "지우는 중…" : "삭제"}</button>
      </div>
    </div>
  );
}

function CompleteBox({ confirming, setConfirming, pending, onComplete }: { confirming: boolean; setConfirming: (v: boolean) => void; pending: boolean; onComplete: () => void }) {
  return confirming ? <div className="rounded-xl border border-[var(--color-leaf-line)] bg-[var(--color-leaf-soft)] p-4"><p className="font-bold">완료 기준을 채웠나요?</p><p className="mt-1 text-sm text-ink-soft">완공하면 크레인이 철수하고 창문에 불이 켜져요.</p><div className="mt-4 flex gap-2"><button type="button" className="candy candy-white flex-1" onClick={() => setConfirming(false)}>아직이요</button><button type="button" className="candy candy-mint flex-1" disabled={pending} onClick={onComplete}>완공하기</button></div></div> : <button type="button" className="candy candy-mint w-full" onClick={() => setConfirming(true)}>완료 신고</button>;
}
