"use client";

import Link from "next/link";
import { HelpCardItem } from "@/components/mailbox/help/HelpCardItem";
import { Empty, ErrorBox, Loading } from "@/components/ui/States";
import { TopBar } from "@/components/ui/TopBar";
import { Agent } from "@/components/ui/Agent";
import { useHelpCards } from "@/lib/hooks/queries";

/** 도움 탭: 내가 막힌 일 카드 목록. 카드는 나만 볼 수 있다. */
export default function HelpPage() {
  const { data: cards, isPending, error } = useHelpCards();

  if (isPending) return <Loading />;
  if (error || !cards) return <ErrorBox error={error} />;
  return (
    <main>
      <TopBar
        title="해결 노트"
        icon="help"
        kicker="SOLVE NOTES"
        sub="막힌 업무를 기록하고, 동료의 해결 경험을 이어 받아요."
        right={<Link href="/help/new" className="candy candy-mint">+ 새 노트</Link>}
      />
      <div className="grid gap-8 px-5 lg:grid-cols-[minmax(0,1fr)_250px] lg:px-0">
        <section className="ring-card p-5 sm:p-6">
          <div className="border-b border-[#eee8da] pb-3"><p className="detail-kicker">MY NOTES</p><h2 className="detail-section-title mt-1">나의 해결 노트 <span className="text-[var(--color-leaf-deep)]">{cards.length}</span></h2></div>
          {cards.length === 0 && <Empty>아직 해결 노트가 없어요. 막힌 일이 생기면 새 노트로 시작해 보세요.</Empty>}
          <ul className="mt-5 grid gap-5 sm:grid-cols-2">{cards.map((c) => <li key={c.id}><HelpCardItem card={c} /></li>)}</ul>
        </section>
        {/* 링링이가 말풍선으로 안내한다 */}
        <aside aria-label="링링이의 안내" className="flex h-fit flex-col items-center gap-1 lg:sticky lg:top-4">
          <div className="ringring-bubble">
            <p className="font-bold text-[#3b3226]">혼자 막혀 있지 않아도 돼요!</p>
            <p className="mt-1.5 text-[13.5px] leading-6 text-[#6b5a46]">상황을 적어 주면 제가 필요한 내용을 정리하고, 비슷한 문제를 해결한 동료의 경험을 찾아 드릴게요. 익명은 꼭 지켜서, 누가 묻고 누가 도왔는지는 서로 몰라요.</p>
          </div>
          <Agent pose="arms" size={132} alt="링링이" className="agent-hop" />
        </aside>
      </div>
    </main>
  );
}
