"use client";

import { useParams, useRouter } from "next/navigation";
import { useState } from "react";
import { HelpChat } from "@/components/mailbox/help/HelpChat";
import { STATUS } from "@/components/mailbox/help/HelpCardItem";
import { HelpReport } from "@/components/mailbox/help/HelpReport";
import { Pill } from "@/components/ui/Pill";
import { ErrorBox, Loading } from "@/components/ui/States";
import { TopBar } from "@/components/ui/TopBar";
import { useDeleteHelpCard, useHelpCard } from "@/lib/hooks/queries";

/** 카드 선택 → 리포트가 있으면 리포트, 없으면 AI와 대화 (이어 하기) */
export default function HelpCardPage() {
  const id = Number(useParams<{ id: string }>()?.id);
  const router = useRouter();
  const { data: card, isPending, error } = useHelpCard(id);
  const remove = useDeleteHelpCard();
  const [confirming, setConfirming] = useState(false);

  if (isPending) return <Loading />;
  if (error || !card) return <ErrorBox error={error} />;
  const s = STATUS[card.status];

  return (
    <main>
      <TopBar
        title={card.title}
        back="/help"
        sub={
          <span className="flex flex-wrap items-center gap-1.5">
            <Pill tone={s.tone}>{s.label}</Pill>
            {card.goal && <span>{card.goal.title}</span>}
          </span>
        }
        right={
          confirming ? (
            <span className="flex items-center gap-1.5 text-[13px]">
              <span className="text-ink-soft">카드를 지울까요?</span>
              <button type="button" className="rounded-full bg-pink-soft px-3 py-1.5" onClick={() => remove.mutate(card.id, { onSuccess: () => router.replace("/help") })}>
                지우기
              </button>
              <button type="button" className="rounded-full bg-white px-3 py-1.5" onClick={() => setConfirming(false)}>
                취소
              </button>
            </span>
          ) : (
            <button type="button" className="rounded-full bg-paper/70 px-3 py-1.5 text-[13px] text-ink-soft" onClick={() => setConfirming(true)}>
              카드 삭제
            </button>
          )
        }
      />
      <div className="px-5 lg:px-0">{card.status === "reported" ? <HelpReport card={card} /> : <HelpChat card={card} />}</div>
    </main>
  );
}
