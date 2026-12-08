"use client";

import { useState } from "react";
import type { HelpCardDetail, HelpReportRow } from "@/lib/api/types";
import { AgentSteps } from "./AgentSteps";

function CopyButton({ text }: { text: string }) {
  const [done, setDone] = useState(false);
  return (
    <button
      type="button"
      onClick={async () => {
        try {
          await navigator.clipboard.writeText(text);
          setDone(true);
          setTimeout(() => setDone(false), 1500);
        } catch {
          /* 클립보드를 못 쓰는 환경 */
        }
      }}
      className="detail-action shrink-0"
      aria-label="이 항목 복사"
    >
      {done ? "복사했어요" : "복사"}
    </button>
  );
}

const rowsText = (rows: HelpReportRow[]) => rows.map((r) => `${r.label}: ${r.text}`).join("\n");

/** 문서형 리포트: 왼쪽 목차, 오른쪽 내용과 복사 */
function Section({ title, copy, children }: { title: string; copy: string; children: React.ReactNode }) {
  return (
    <section className="grid gap-3 border-b border-[#deded0] py-6 last:border-0 sm:grid-cols-[8rem_1fr] sm:gap-7">
      <h3 className="font-semibold text-[15px]">{title}</h3>
      <div className="flex items-start gap-4">
        <div className="min-w-0 flex-1 text-[14px] leading-7">{children}</div>
        {copy && <CopyButton text={copy} />}
      </div>
    </section>
  );
}

function Rows({ rows, empty }: { rows: HelpReportRow[]; empty: string }) {
  if (!rows.length) return <p className="text-ink-soft">{empty}</p>;
  return (
    <dl className="flex flex-col gap-1.5">
      {rows.map((r) => (
        <div key={r.label}>
          <dt className="inline font-semibold">{r.label}</dt>
          <dd className="inline"> · {r.text}</dd>
        </div>
      ))}
    </dl>
  );
}

/** 카드를 눌렀는데 리포트가 있으면 바로 이 화면. 대화에서 정리한 내용 + 고른 해결 경험 + 해결 가이드. */
export function HelpReport({ card }: { card: HelpCardDetail }) {
  const r = card.report!;
  const guideText = [r.guide.headline, ...r.guide.steps.map((s, i) => `${i + 1}. ${s}`), `확인: ${r.guide.check}`].join("\n");
  return (
    <div className="grid gap-10 lg:grid-cols-[minmax(0,1fr)_240px]">
      <div className="min-w-0">
        <div className="border-b border-[#d9d9ca] pb-4"><p className="detail-kicker">SOLUTION GUIDE</p><h2 className="mt-1 text-[22px] font-bold">해결 가이드 리포트</h2><p className="mt-1 text-sm text-ink-soft">대화에서 정리한 상황과 참고한 경험을 한눈에 확인하세요.</p></div>
        <div>
          <Section title="상세 정보" copy={rowsText(r.detail)}>
            <Rows rows={r.detail} empty="대화에서 나오지 않았어요" />
          </Section>
          <Section title="담당 업무" copy={rowsText(r.task)}>
            <Rows rows={r.task} empty="대화에서 나오지 않았어요" />
          </Section>
          <Section title="막힌 점" copy={rowsText(r.blocker)}>
            <Rows rows={r.blocker} empty={card.title} />
          </Section>
          <Section title="참고한 해결" copy={r.solution ? `${r.solution.title}\n${r.solution.summary}` : ""}>
            {r.solution ? (
              <>
                <p className="font-semibold">{r.solution.title}</p>
                <p>{r.solution.summary}</p>
                <p className="mt-1 text-[12px] text-ink-soft">{r.solution.why} · 이 경험을 남긴 동료 정원에 꽃이 피었어요 🌸</p>
              </>
            ) : (
              <p className="text-ink-soft">맞는 동료 해결 경험이 없어서, 대화한 내용만으로 가이드를 만들었어요.</p>
            )}
          </Section>
          <Section title="해결 가이드" copy={guideText}>
            <p className="font-semibold">{r.guide.headline}</p>
            <ol className="mt-1.5 flex list-decimal flex-col gap-1 pl-5">
              {r.guide.steps.map((s, i) => (
                <li key={i}>{s}</li>
              ))}
            </ol>
            <p className="mt-3 border-l-2 border-[#dfbd68] bg-[#f7efd7] px-3 py-2 text-[13px]">확인하기 · {r.guide.check}</p>
          </Section>
        </div>
      </div>
      <details className="h-fit border-t border-[#b9c9ac] pt-4 lg:border-t-0 lg:border-l lg:pl-6">
        <summary className="cursor-pointer font-semibold text-[15px]">AI가 거친 단계 보기</summary>
        <div className="mt-3">
          <AgentSteps steps={card.steps} />
        </div>
      </details>
    </div>
  );
}
