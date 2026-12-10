"use client";

import clsx from "clsx";
import { useState } from "react";
import type { HelpSolution } from "@/lib/api/types";
import { Agent } from "../../ui/Agent";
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
      // 링링이가 직접 알려 주는 안내 카드: 테두리 없는 크림색 바탕, 버튼은 다른 주요 버튼처럼 나무색.
      // 가운데 정렬로 시무룩한 링링이 → 안내 → 버튼 순서로 쌓는다
      <div className="flex flex-col items-center rounded-[20px] bg-[#fffaf0] px-5 py-6 text-center sm:px-6">
        <Agent pose="sad" size={72} alt="시무룩한 링링이" />
        <p className="mt-3 text-[16px] font-bold text-[#3b3226]">비슷한 해결 경험을 찾지 못했어요</p>
        <p className="mt-1 text-[13.5px] leading-6 text-[#6b5a46]">대화한 내용만으로 해결 가이드를 만들어 드릴게요.</p>
        <button type="button" className="candy candy-wood mt-4 w-full sm:w-auto sm:min-w-48" disabled={busy} onClick={() => onChoose(null)}>
          {busy ? "가이드 만드는 중…" : "해결 가이드 받기"}
        </button>
      </div>
    );
  }

  return (
    // 찾지 못했을 때 카드와 같은 모양: 테두리 없는 크림색 바탕에 가운데 정렬로 신난 링링이 → 안내 → 고르기 칸 → 버튼
    <div className="flex flex-col items-center rounded-[20px] bg-[#fffaf0] px-5 py-6 text-center sm:px-6">
      <Agent pose="excited" size={80} alt="신난 링링이" />
      <p className="mt-3 text-[16px] font-bold text-[#3b3226]">비슷한 문제를 동료들은 이렇게 해결했어요</p>
      <p className="mt-1 text-[13.5px] leading-6 text-[#6b5a46]">누가 했는지는 보이지 않아요. 가장 도움이 될 것 같은 방법 하나를 골라 주세요.</p>
      <ul className="mt-4 grid w-full gap-2.5 text-left lg:grid-cols-3" role="radiogroup" aria-label="해결 경험">
        {solutions.map((s, i) => (
          <li key={s.id}>
            <button
              type="button"
              role="radio"
              aria-checked={picked === s.id}
              onClick={() => setPicked(s.id)}
              className={clsx(
                "flex h-full w-full flex-col rounded-[18px] border-2 p-4 text-left transition-colors",
                // 고른 칸은 다른 고르기 칸(관련 목표·상위 목표)과 같은 초록
                picked === s.id ? "border-[var(--color-leaf-deep)] bg-[var(--color-leaf-soft)]" : "border-[#e3d6c0] bg-white hover:border-[#d8c7a8] hover:bg-[#f6eedf]",
              )}
            >
              <span className="flex items-center gap-2">
                {/* 번호: 테두리 없이 한 가지 연한 갈색으로 채운 동그라미 */}
                <span className="grid size-6 shrink-0 place-items-center rounded-full bg-[#ecd6b2] text-[12px] font-extrabold text-[#7a5636]">{i + 1}</span>
                <span className="min-w-0 flex-1 text-[15px] font-bold leading-snug text-[#3b3226]">{s.title}</span>
              </span>
              <span className="mt-2 text-[14px] leading-relaxed text-[#3b3226]">{s.summary}</span>
              <span className="mt-2 text-[12.5px] leading-relaxed text-[#8a7a64]">{s.why}</span>
              <span className="mt-auto pt-3">
                <Pill tone="sky">비슷한 정도 {Math.round(s.similarity * 100)}%</Pill>
              </span>
            </button>
          </li>
        ))}
      </ul>
      <div className="mt-4 flex w-full flex-col gap-2 sm:flex-row sm:justify-center">
        <button type="button" className="candy candy-white sm:min-w-40" disabled={busy} onClick={() => onChoose(null)}>
          맞는 게 없어요
        </button>
        <button type="button" className="candy candy-wood sm:min-w-64" disabled={picked === null || busy} onClick={() => onChoose(picked)}>
          {busy ? "해결 가이드 만드는 중…" : picked === null ? "하나를 골라 주세요" : "이 방법으로 해결 가이드 받기"}
        </button>
      </div>
      <p className="mt-2 text-[12px] text-[#8a7a64]">고른 해결 경험을 남긴 동료 정원에 꽃이 한 송이 피어요.</p>
    </div>
  );
}
