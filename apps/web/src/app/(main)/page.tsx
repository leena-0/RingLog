"use client";

import { useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { CharacterBadge } from "@/components/character/Character";
import { GoalCard } from "@/components/goal/GoalCard";
import { Card } from "@/components/ui/Card";
import { Pill } from "@/components/ui/Pill";
import { ErrorBox, Loading } from "@/components/ui/States";
import { VillageScene } from "@/components/village/VillageScene";
import { api, API_MODE } from "@/lib/api";
import { landOf } from "@/lib/customize";
import { shortDate } from "@/lib/format";
import { useMe, useVillage } from "@/lib/hooks/queries";

export default function VillagePage() {
  const router = useRouter();
  const me = useMe();
  const qc = useQueryClient();
  const { data: v, isPending, error } = useVillage();

  if (isPending) return <Loading label="마을을 그리는 중" />;
  if (error || !v) return <ErrorBox error={error} />;

  const profile = me.data?.profile;
  const active = v.goals.filter((g) => g.craneActive).length;

  return (
    <main className="lg:grid lg:grid-cols-[minmax(0,1.35fr)_minmax(0,1fr)] lg:gap-8 lg:items-start">
      {/* 왼쪽(PC) / 위(모바일): 마을 그림 */}
      <div className="lg:sticky lg:top-4">
        <header className="pt-safe lg:pt-2 px-5 lg:px-0 flex items-start justify-between gap-3">
          <div className="min-w-0">
            <p className="text-[14px] text-ink-soft">{v.quarter.label} · 오늘 {shortDate(v.today)}</p>
            <h1 className="font-[family-name:var(--font-display)] text-[28px] lg:text-[34px] leading-tight truncate">{profile?.villageName ?? `${me.data?.name}님의 마을`}</h1>
            <Pill tone="sky" className="mt-1">
              <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" aria-hidden="true"><rect x="5" y="11" width="14" height="10" rx="3" /><path d="M8 11V8a4 4 0 0 1 8 0v3" /></svg>
              나만 보여요
            </Pill>
          </div>
          <Link href="/customize" aria-label="마을 꾸미기" className="lg:hidden shrink-0 flex flex-col items-center text-[12px] text-ink-soft font-[family-name:var(--font-display)]">
            <CharacterBadge kind={profile?.characterId} outfitId={profile?.outfitId} size={52} ring />
            꾸미기
          </Link>
        </header>

        <section aria-label="마을 그림" className="px-3 lg:px-0 mt-3">
          <div className="rounded-[var(--radius-blob)] overflow-hidden shadow-[var(--shadow-soft)] border-2 border-paper">
            <VillageScene
              village={v}
              theme={landOf(profile?.landId)}
              me={profile ? { characterId: profile.characterId, outfitId: profile.outfitId } : null}
              villageName={profile?.villageName}
              onSelectGoal={(id) => router.push(`/goals/${id}`)}
              onSelectRing={(qid) => router.push(`/album/${qid}`)}
              onOpenMailbox={() => router.push("/mailbox")}
            />
          </div>
          <p className="text-center text-[12px] text-ink-soft mt-1.5">건물을 누르면 근거 일지, 나이테를 누르면 지난 분기 앨범이 열려요</p>
        </section>

        <div className="px-5 lg:px-0 mt-3 grid grid-cols-3 gap-2 text-center">
          <Card className="p-2.5">
            <div className="text-[12px] text-ink-soft">건물</div>
            <div className="font-[family-name:var(--font-display)] text-[20px]">{v.goals.length}채</div>
          </Card>
          <Card className="p-2.5">
            <div className="text-[12px] text-ink-soft">크레인 가동</div>
            <div className="font-[family-name:var(--font-display)] text-[20px]">{active}대</div>
          </Card>
          <Card className="p-2.5">
            <div className="text-[12px] text-ink-soft">정원 꽃</div>
            <div className="font-[family-name:var(--font-display)] text-[20px]">{v.flowers.length}송이</div>
          </Card>
        </div>
      </div>

      {/* 오른쪽(PC) / 아래(모바일): 목록 */}
      <div className="lg:pt-16">
        {v.mailboxCount > 0 && (
          <Link href="/mailbox" className="mx-5 lg:mx-0 mt-4 lg:mt-0 flex items-center gap-3 rounded-[24px] bg-lemon-soft border-2 border-lemon p-3.5 hover:brightness-[1.02]">
            <span aria-hidden="true" className="grid size-10 place-items-center rounded-full bg-lemon font-[family-name:var(--font-display)]">{v.mailboxCount}</span>
            <span className="flex-1 text-[15px]">우체통에 확인할 소식이 있어요</span>
            <span aria-hidden="true">›</span>
          </Link>
        )}

        <section className="px-5 lg:px-0 mt-5">
          <div className="flex items-baseline justify-between">
            <h2 className="font-[family-name:var(--font-display)] text-[20px]">이번 분기 건물</h2>
            <Link href="/goals/new" className="font-[family-name:var(--font-display)] text-[15px] text-pink-deep min-h-11 flex items-center">+ 목표 등록</Link>
          </div>
          <ul className="mt-1 flex flex-col gap-2.5">
            {v.goals.map((g, i) => (
              <li key={g.id}>
                <GoalCard goal={g} index={i} />
              </li>
            ))}
          </ul>
        </section>

        {v.flowers.length > 0 && (
          <section className="px-5 lg:px-0 mt-6">
            <h2 className="font-[family-name:var(--font-display)] text-[20px]">내 정원</h2>
            <p className="text-[13px] text-ink-soft">동료를 도와 해결하면 그 동료 이름의 꽃이 피어요</p>
            <ul className="mt-2 flex flex-wrap gap-2">
              {v.flowers.map((f) => (
                <li key={f.id}>
                  <Pill tone="pink">✿ {f.name} · {shortDate(f.date)}</Pill>
                </li>
              ))}
            </ul>
          </section>
        )}

        <footer className="px-5 lg:px-0 mt-8 flex justify-center lg:justify-start gap-4 text-[14px] text-ink-soft">
          {API_MODE === "mock" && <Link href="/demo" className="underline min-h-11 flex items-center">시연 도구</Link>}
          <button
            type="button"
            className="underline min-h-11"
            onClick={async () => {
              await api.logout();
              qc.clear();
              router.replace("/login");
            }}
          >
            {API_MODE === "mock" ? "다른 사용자로 보기" : "로그아웃"}
          </button>
        </footer>
      </div>
    </main>
  );
}
