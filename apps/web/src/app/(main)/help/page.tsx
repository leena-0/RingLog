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
      <div className="grid gap-6 px-5 lg:px-0">
        {/* 링링이가 말풍선으로 안내한다. 화면 크기와 상관없이 노트 위에 링링이(왼쪽)와 말풍선(오른쪽)을 한 줄로 둔다.
            말풍선은 남은 너비를 다 써서 오른쪽 끝이 아래 노트 칸과 맞는다 */}
        <aside aria-label="링링이의 안내" className="flex items-center gap-3 sm:gap-4">
          <Agent pose="arms" size={132} alt="링링이" className="agent-hop h-auto w-20 shrink-0 sm:w-24 lg:w-28" />
          <div className="ringring-bubble min-w-0 flex-1">
            <p className="font-bold text-[#3b3226]">혼자 막혀 있지 않아도 돼요!</p>
            {/* 넓은 화면에서는 한 줄에 다 들어가는 길이. 좁은 화면에서 줄이 바뀌어도 마지막 줄에 낱말 하나만 남지 않게(text-pretty) */}
            <p className="mt-1.5 text-[13.5px] leading-6 text-[#6b5a46] break-keep text-pretty">상황을 적어 주면 제가 내용을 정리하고, 비슷한 문제를 해결한 동료의 경험을 찾아 드릴게요. 익명은 꼭 지켜서, 누가 묻고 도왔는지는 서로 몰라요.</p>
          </div>
        </aside>
        <section className="ring-card p-5 sm:p-6">
          <div className="border-b border-[#eee8da] pb-3"><p className="detail-kicker">MY NOTES</p><h2 className="detail-section-title mt-1">나의 해결 노트 <span className="text-[var(--color-leaf-deep)]">{cards.length}</span></h2></div>
          {cards.length === 0 && <Empty>아직 해결 노트가 없어요. 막힌 일이 생기면 새 노트로 시작해 보세요.</Empty>}
          <ul className="mt-5 grid gap-5 sm:grid-cols-2">{cards.map((c) => <li key={c.id}><HelpCardItem card={c} /></li>)}</ul>
        </section>
      </div>
    </main>
  );
}
