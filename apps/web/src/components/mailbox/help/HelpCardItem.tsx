import Link from "next/link";
import type { HelpCard, HelpCardStatus } from "@/lib/api/types";
import { Pill, type Tone } from "../../ui/Pill";

export const STATUS: Record<HelpCardStatus, { label: string; tone: Tone }> = {
  draft: { label: "새 카드", tone: "gray" },
  chatting: { label: "대화 중", tone: "sky" },
  choosing: { label: "고르는 중", tone: "lemon" },
  reported: { label: "리포트", tone: "mint" },
};

/** "12/1" */
const md = (d: string) => `${Number(d.slice(5, 7))}/${Number(d.slice(8, 10))}`;

/** 막힌 일 카드. 리포트가 있으면 누를 때 리포트로, 없으면 AI와 대화로 간다. */
export function HelpCardItem({ card }: { card: HelpCard }) {
  const s = STATUS[card.status];
  return (
    <Link href={`/help/${card.id}`} className="note-card group">
      {/* 왼쪽 스프링: 링이 종이 구멍을 꿰고 있다. 카드 높이만큼만 보인다 */}
      <span className="note-spiral" aria-hidden="true">{Array.from({ length: 14 }, (_, i) => <i key={i} />)}</span>
      <span className="flex h-7 items-center gap-2">
        <span className="min-w-0 flex-1 truncate text-[17px] font-semibold leading-7">{card.title}</span>
        <Pill tone={s.tone}>{s.label}</Pill>
        <span aria-hidden="true" className="text-lg text-[var(--color-leaf-deep)] transition-transform group-hover:translate-x-1">↗</span>
      </span>
      <span className="note-card-rule" aria-hidden="true" />
      <dl className="grid grid-cols-[4.5rem_1fr] items-center gap-x-2 text-[13px] leading-7">
        <dt className="text-ink-soft">진행도</dt>
        <dd className="flex items-center gap-2">
          <span className="w-9 tabular-nums">{card.progress}%</span>
          <span className="h-1.5 max-w-32 flex-1 overflow-hidden rounded-full bg-[#e2e5d9]" aria-hidden="true">
            <span className="block h-full rounded-full bg-mint" style={{ width: `${card.progress}%` }} />
          </span>
        </dd>
        <dt className="text-ink-soft">진행 기간</dt>
        <dd>
          {md(card.createdAt)} ~ {card.status === "reported" ? md(card.updatedAt) : "진행 중"}
        </dd>
        <dt className="text-ink-soft">관련 목표</dt>
        <dd className="truncate">{card.goal?.title ?? "선택 안 함"}</dd>
        {card.chosenTitle && (
          <>
            <dt className="text-ink-soft">참고한 해결</dt>
            <dd className="truncate">{card.chosenTitle}</dd>
          </>
        )}
      </dl>
    </Link>
  );
}
