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
        sub="막힌 업무를 카드로 만들면, AI가 비슷한 문제를 먼저 해결한 동료들의 경험을 이름 없이 찾아 줘요"
        right={
          !adding && (
            <button type="button" className="candy !min-h-11 !px-4 !text-[15px]" onClick={() => setAdding(true)}>
              + 새 카드
            </button>
          )
        }
      />
      <div className="grid gap-3 px-5 lg:grid-cols-2 lg:px-0">
        {adding && <NewHelpCard onCancel={() => setAdding(false)} />}
        {cards.length === 0 && !adding && (
          <div className="lg:col-span-2">
            <Empty>
              아직 카드가 없어요.
              <br />
              막힌 일이 생기면 &lsquo;+ 새 카드&rsquo;로 시작해 보세요.
            </Empty>
          </div>
        )}
        {cards.map((c) => (
          <HelpCardItem key={c.id} card={c} />
        ))}
      </div>
    </main>
  );
}
