"use client";

import { useState } from "react";
import { HelpCardItem } from "@/components/mailbox/help/HelpCardItem";
import { NewHelpCard } from "@/components/mailbox/help/NewHelpCard";
import { Empty, ErrorBox, Loading } from "@/components/ui/States";
import { TopBar } from "@/components/ui/TopBar";
import { useHelpCards } from "@/lib/hooks/queries";

/** 도움 탭: 내가 막힌 일 카드 목록. 카드는 나만 볼 수 있다. */
export default function HelpPage() {
  const { data: cards, isPending, error } = useHelpCards();
  const [adding, setAdding] = useState(false);

  if (isPending) return <Loading />;
  if (error || !cards) return <ErrorBox error={error} />;
  return (
    <main>
      <TopBar
        title="해결 노트"
        icon="help"
        kicker="SOLVE NOTES"
        sub="막힌 업무를 기록하고, 동료의 해결 경험을 이어 받아요."
        right={
          !adding && (
            <button type="button" className="candy candy-mint" onClick={() => setAdding(true)}>
              + 새 노트
            </button>
          )
        }
      />
      <div className="grid gap-8 px-5 lg:grid-cols-[minmax(0,1fr)_250px] lg:px-0">
        <section className="ring-card p-5 sm:p-6">
          <div className="border-b border-[#eee8da] pb-3"><p className="detail-kicker">MY NOTES</p><h2 className="detail-section-title mt-1">나의 해결 노트 <span className="text-[var(--color-leaf-deep)]">{cards.length}</span></h2></div>
          {adding && <div className="mt-5"><NewHelpCard onCancel={() => setAdding(false)} /></div>}
          {cards.length === 0 && !adding && <Empty>아직 해결 노트가 없어요. 막힌 일이 생기면 새 노트로 시작해 보세요.</Empty>}
          <div className="divide-y divide-[#deded0]">{cards.map((c) => <HelpCardItem key={c.id} card={c} />)}</div>
        </section>
        <aside className="ring-card h-fit bg-[linear-gradient(160deg,#fffdf8,var(--color-leaf-soft))] p-5"><p className="detail-kicker">A LITTLE HELP</p><h3 className="mt-2 font-semibold">혼자 막혀 있지 않아도 돼요</h3><p className="mt-2 text-sm leading-6 text-ink-soft">상황을 적으면 AI가 필요한 내용을 정리하고 비슷한 문제를 해결한 동료의 경험을 이름 없이 찾아요.</p><span className="mt-4 inline-block text-2xl" aria-hidden="true">🌱</span></aside>
      </div>
    </main>
  );
}
