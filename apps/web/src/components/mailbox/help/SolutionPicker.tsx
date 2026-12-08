"use client";

import clsx from "clsx";
import { useState } from "react";
import type { HelpSolution } from "@/lib/api/types";
import { Pill } from "../../ui/Pill";

/** 동료 해결 경험(익명) 최대 3개 중 하나를 고른다. 고른 경험 주인 정원에 꽃이 핀다. */
export function SolutionPicker({
  solutions,
  busy,
  onChoose,
}: {
  solutions: HelpSolution[];
  busy: boolean;
  onChoose: (solutionId: number | null) => void;
}) {
  const [picked, setPicked] = useState<number | null>(null);

  if (solutions.length === 0) {
    return (
      <div className="rounded-[22px] border-2 border-dashed border-line bg-white/60 p-4 text-center">
        <p className="font-[family-name:var(--font-display)] text-[16px]">비슷한 해결 경험을 찾지 못했어요</p>
        <p className="mt-1 text-[13px] text-ink-soft">대화한 내용만으로 해결 가이드를 만들어 드릴게요.</p>
        <button type="button" className="candy mt-3" disabled={busy} onClick={() => onChoose(null)}>
          {busy ? "가이드 만드는 중…" : "해결 가이드 받기"}
        </button>
      </div>
    );
  }

  return (
    <div>
      <p className="font-[family-name:var(--font-display)] text-[17px]">비슷한 문제를 동료들은 이렇게 해결했어요</p>
      <p className="text-[13px] text-ink-soft">누가 했는지는 보이지 않아요. 가장 도움이 될 것 같은 방법 하나를 골라 주세요.</p>
      <ul className="mt-3 grid gap-2.5 lg:grid-cols-3" role="radiogroup" aria-label="해결 경험">
        {solutions.map((s, i) => (
          <li key={s.id}>
            <button
              type="button"
              role="radio"
              aria-checked={picked === s.id}
              onClick={() => setPicked(s.id)}
              className={clsx(
                "flex h-full w-full flex-col rounded-[22px] border-2 bg-paper p-3.5 text-left shadow-[var(--shadow-soft)] transition-colors",
                picked === s.id ? "border-pink bg-pink-soft/40" : "border-line hover:border-pink/60",
              )}
            >
              <span className="flex items-center gap-2">
                <span className="grid size-6 shrink-0 place-items-center rounded-full bg-lemon text-[12px] font-bold">{i + 1}</span>
                <span className="min-w-0 flex-1 font-[family-name:var(--font-display)] text-[15px] leading-snug">{s.title}</span>
              </span>
              <span className="mt-2 text-[14px] leading-relaxed">{s.summary}</span>
              <span className="mt-2 text-[12px] text-ink-soft">{s.why}</span>
              <span className="mt-auto pt-2">
                <Pill tone="sky">비슷한 정도 {Math.round(s.similarity * 100)}%</Pill>
              </span>
            </button>
          </li>
        ))}
      </ul>
      <div className="mt-3 flex flex-col gap-2 sm:flex-row">
        <button type="button" className="candy candy-white sm:w-fit" disabled={busy} onClick={() => onChoose(null)}>
          맞는 게 없어요
        </button>
        <button type="button" className="candy flex-1" disabled={picked === null || busy} onClick={() => onChoose(picked)}>
          {busy ? "해결 가이드 만드는 중…" : picked === null ? "하나를 골라 주세요" : "이 방법으로 해결 가이드 받기 🌸"}
        </button>
      </div>
      <p className="mt-1.5 text-[12px] text-ink-soft">고른 해결 경험을 남긴 동료 정원에 꽃이 한 송이 피어요.</p>
    </div>
  );
}
