"use client";

import { useRouter, useParams } from "next/navigation";
import { useState } from "react";
import { FloorProgress } from "@/components/ui/FloorProgress";
import { CharacterBadge } from "@/components/character/Character";
import { Card } from "@/components/ui/Card";
import { Pill } from "@/components/ui/Pill";
import { Empty, ErrorBox, Loading } from "@/components/ui/States";
import { TopBar } from "@/components/ui/TopBar";
import { Building } from "@/components/village/Building";
import { colorFor } from "@/components/village/palette";
import { shortDate, percent } from "@/lib/format";
import { useCompleteGoal, useGoal, useMe } from "@/lib/hooks/queries";

export default function GoalDetailPage() {
  const router = useRouter();
  const id = Number(useParams<{ id: string }>().id);
  const me = useMe();
  const { data: g, isPending, error } = useGoal(id);
  const complete = useCompleteGoal();
  const [confirming, setConfirming] = useState(false);
  const [showAll, setShowAll] = useState(false);

  if (isPending) return <Loading />;
  if (error || !g) return <ErrorBox error={error} />;

  const done = g.stage === "completed";
  const myDays = g.members.find((m) => m.userId === me.data?.id)?.workDays ?? 0;
  const links = showAll ? g.myLinks : g.myLinks.slice(0, 6);
  // 그날 완성된 층 (공동 목표는 모두의 작업일을 합쳐 서버가 계산)
  const floorsDoneOn = (date: string) => g.floorCompletedOn.filter((f) => f.date === date).map((f) => f.floor);
  const byDate = links.reduce<Record<string, typeof links>>((acc, l) => ((acc[l.date] ??= []).push(l), acc), {});

  return (
    <main>
      <TopBar title={g.title} back="/" sub={<>회사 목표 · {g.companyGoalTitle}</>} />

      <div className="px-5 lg:px-0 flex flex-col gap-3 lg:grid lg:grid-cols-2 lg:gap-6 lg:items-start">
        <div className="flex flex-col gap-3">
        <Card className="flex items-end gap-3 bg-[linear-gradient(180deg,#E8F6FF,#fff)]">
          <svg viewBox="0 0 120 150" className="w-28 shrink-0" aria-hidden="true">
            <ellipse cx={60} cy={130} rx={56} ry={12} fill="#C8F1DE" />
            <Building goal={g} x={52} baseY={128} color={colorFor(g.id)} />
          </svg>
          <dl className="grid grid-cols-2 gap-x-4 gap-y-2 flex-1 pb-1">
            <div>
              <dt className="text-[12px] text-ink-soft">층수</dt>
              <dd className="font-[family-name:var(--font-display)] text-[24px]">{done ? "완공" : g.stage === "lot" ? "부지" : `${g.floors}층`}</dd>
            </div>
            <div>
              <dt className="text-[12px] text-ink-soft">작업일{g.isShared ? " (합계)" : ""}</dt>
              <dd className="font-[family-name:var(--font-display)] text-[24px]">{g.workDays}일</dd>
            </div>
            <div>
              <dt className="text-[12px] text-ink-soft">크레인</dt>
              <dd className="font-[family-name:var(--font-display)] text-[16px]">{done ? "철수" : g.craneActive ? "가동 중" : "멈춤"}</dd>
            </div>
            <div>
              <dt className="text-[12px] text-ink-soft">마지막 작업</dt>
              <dd className="font-[family-name:var(--font-display)] text-[16px]">{g.lastWorkDate ? shortDate(g.lastWorkDate) : "-"}</dd>
            </div>
          </dl>
        </Card>

        {!done && (
          <Card>
            <div className="flex justify-between text-[14px]">
              <span className="font-[family-name:var(--font-display)]">다음 층까지</span>
              <span className="text-ink-soft">작업일 {g.nextFloorIn}일 남음</span>
            </div>
            <div className="mt-2"><FloorProgress workDays={g.workDays} /></div>
            <p className="text-[12px] text-ink-soft mt-2">확정된 일지가 있는 날 하루 = 작업일 1일 · 5일마다 1층</p>
          </Card>
        )}

        {g.isShared && (
          <Card>
            <h2 className="font-[family-name:var(--font-display)] text-[17px]">함께 짓는 사람</h2>
            <ul className="mt-2 flex flex-col gap-2">
              {g.members.map((m) => (
                <li key={m.userId} className="flex items-center gap-2.5">
                  <CharacterBadge kind={m.characterId} outfitId={m.outfitId} size={40} ring />
                  <span className="flex-1 text-[15px]">{m.name}{m.userId === me.data?.id ? " (나)" : ""}</span>
                  <span className="text-[14px] text-ink-soft">작업일 {m.workDays}일</span>
                </li>
              ))}
            </ul>
            <p className="text-[12px] text-ink-soft mt-2">층수는 모두의 작업일을 합쳐 계산해요. 아래 근거에는 내 일지만 보여요.</p>
          </Card>
        )}

        <Card>
          <h2 className="font-[family-name:var(--font-display)] text-[17px]">완료 기준</h2>
          <p className="text-[15px] mt-1 leading-relaxed">{g.doneCriteria}</p>
        </Card>

        {!done && (
          <div className="mt-2 hidden lg:block">
            <CompleteBox confirming={confirming} setConfirming={setConfirming} pending={complete.isPending} onComplete={() => complete.mutate(g.id, { onSuccess: () => router.replace("/") })} />
          </div>
        )}
        </div>

        <section aria-labelledby="links-title">
          <div className="flex items-baseline justify-between mt-2">
            <h2 id="links-title" className="font-[family-name:var(--font-display)] text-[20px]">이 건물을 올린 내 일지</h2>
            <span className="text-[13px] text-ink-soft">내 작업일 {myDays}일</span>
          </div>
          {g.myLinks.length === 0 && <Empty>아직 연결된 일지가 없어요. Slack 일지 채널에 평소처럼 써 주세요.</Empty>}
          <ol className="mt-2 flex flex-col gap-2">
            {Object.entries(byDate).map(([date, items]) => (
              <li key={date}>
                <Card className="p-3.5">
                  <div className="flex justify-between items-center">
                    <span className="font-[family-name:var(--font-display)] text-[15px]">{shortDate(date)}</span>
                    {(() => {
                      const floors = floorsDoneOn(date);
                      return floors.length > 0 && <Pill tone="mint">🎉 {floors.join("·")}층 완성{g.isShared ? " · 함께" : ""}</Pill>;
                    })()}
                  </div>
                  <ul className="mt-1.5 flex flex-col gap-1">
                    {items.map((l) => (
                      <li key={l.linkId} className="text-[14px] leading-snug">
                        {l.parentText && <span className="text-ink-soft">{l.parentText} › </span>}
                        {l.text}
                        <span className="ml-1.5 text-[11px] text-ink-soft">확신 {percent(l.confidence)}</span>
                        {l.slackPermalink && (
                          <a href={l.slackPermalink} target="_blank" rel="noreferrer" className="ml-1.5 text-[11px] underline text-ink-soft">
                            Slack 원문
                          </a>
                        )}
                      </li>
                    ))}
                  </ul>
                </Card>
              </li>
            ))}
          </ol>
          {g.myLinks.length > 6 && (
            <button type="button" className="candy candy-white w-full mt-3" onClick={() => setShowAll((v) => !v)}>
              {showAll ? "접기" : `일지 ${g.myLinks.length}개 모두 보기`}
            </button>
          )}
        </section>

        {!done && (
          <div className="mt-2 lg:hidden">
            {confirming ? (
              <Card className="bg-mint-soft border-mint">
                <p className="font-[family-name:var(--font-display)] text-[17px]">완료 기준을 채웠나요?</p>
                <p className="text-[14px] text-ink-soft mt-1">완공하면 크레인이 철수하고 창문에 불이 켜져요.</p>
                <div className="mt-3 flex gap-2">
                  <button type="button" className="candy candy-white flex-1" onClick={() => setConfirming(false)}>아직이요</button>
                  <button type="button" className="candy candy-mint flex-1" disabled={complete.isPending} onClick={() => complete.mutate(g.id, { onSuccess: () => router.replace("/") })}>
                    완공하기
                  </button>
                </div>
              </Card>
            ) : (
              <button type="button" className="candy w-full" onClick={() => setConfirming(true)}>완료 신고</button>
            )}
          </div>
        )}
      </div>
    </main>
  );
}

function CompleteBox({ confirming, setConfirming, pending, onComplete }: { confirming: boolean; setConfirming: (v: boolean) => void; pending: boolean; onComplete: () => void }) {
  return confirming ? (
    <Card className="bg-mint-soft border-mint">
      <p className="font-[family-name:var(--font-display)] text-[17px]">완료 기준을 채웠나요?</p>
      <p className="text-[14px] text-ink-soft mt-1">완공하면 크레인이 철수하고 창문에 불이 켜져요.</p>
      <div className="mt-3 flex gap-2">
        <button type="button" className="candy candy-white flex-1" onClick={() => setConfirming(false)}>아직이요</button>
        <button type="button" className="candy candy-mint flex-1" disabled={pending} onClick={onComplete}>완공하기</button>
      </div>
    </Card>
  ) : (
    <button type="button" className="candy w-full" onClick={() => setConfirming(true)}>완료 신고</button>
  );
}
