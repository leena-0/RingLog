"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { useCreateHelpCard, useVillage } from "@/lib/hooks/queries";

/** 막힌 업무 이름으로 새 카드를 만든다. 만들면 바로 AI와 대화로 간다. */
export function NewHelpCard({ onCancel }: { onCancel: () => void }) {
  const router = useRouter();
  const village = useVillage();
  const create = useCreateHelpCard();
  const [title, setTitle] = useState("");
  const [goalId, setGoalId] = useState<number | null>(null);
  const goals = village.data?.goals.filter((g) => g.stage !== "completed") ?? [];

  return (
    <div className="border-l-2 border-[var(--color-leaf-base)] bg-[var(--color-leaf-soft)] px-5 py-5">
      <form
        onSubmit={(e) => {
          e.preventDefault();
          create.mutate({ title, goalId }, { onSuccess: (card) => router.push(`/help/${card.id}`) });
        }}
      >
        <p className="detail-kicker">NEW NOTE</p><h2 className="mt-1 text-[18px] font-semibold">어떤 업무에서 막혔나요?</h2>
        <p className="text-[13px] text-ink-soft mt-1">노트 제목이 돼요. 자세한 상황은 AI가 대화로 여쭤볼게요.</p>
        <label className="mt-3 flex flex-col gap-1.5">
          <span className="text-[13px] text-ink-soft">막힌 업무</span>
          <input
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            maxLength={100}
            autoFocus
            placeholder="예: PG 테스트 서버 결제 승인 타임아웃"
            className="min-h-12 rounded-lg border border-[#cdd3c4] bg-[#fffdf8] px-4 text-[16px] outline-none focus:border-[var(--color-leaf-deep)]"
          />
        </label>
        <label className="mt-3 flex flex-col gap-1.5">
          <span className="text-[13px] text-ink-soft">관련 목표 (선택)</span>
          <select
            value={goalId ?? ""}
            onChange={(e) => setGoalId(e.target.value ? Number(e.target.value) : null)}
            className="min-h-12 rounded-lg border border-[#cdd3c4] bg-[#fffdf8] px-3 text-[16px] outline-none focus:border-[var(--color-leaf-deep)]"
          >
            <option value="">선택 안 함</option>
            {goals.map((g) => (
              <option key={g.id} value={g.id}>
                {g.title}
              </option>
            ))}
          </select>
        </label>
        {create.error && <p className="mt-2 text-[13px] text-pink-deep">카드를 만들지 못했어요. 다시 시도해 주세요.</p>}
        <div className="mt-4 flex gap-2">
          <button type="button" className="candy candy-white flex-1" onClick={onCancel}>
            취소
          </button>
          <button type="submit" className="candy candy-mint flex-1" disabled={title.trim().length < 2 || create.isPending}>
            {create.isPending ? "만드는 중…" : "AI와 이야기 시작"}
          </button>
        </div>
      </form>
    </div>
  );
}
