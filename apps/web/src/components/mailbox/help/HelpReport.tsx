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
      className="shrink-0 rounded-xl border-2 border-line bg-white px-2.5 py-1 text-[12px] text-ink-soft hover:border-pink"
      aria-label="이 항목 복사"
    >
      {done ? "복사했어요" : "복사"}
    </button>
  );
}

const rowsText = (rows: HelpReportRow[]) => rows.map((r) => `${r.label}: ${r.text}`).join("\n");

/** 리포트 한 칸: 왼쪽 제목, 오른쪽 내용 상자 + 복사 */
function Section({ title, copy, children }: { title: string; copy: string; children: React.ReactNode }) {
  return (
    <section className="grid gap-2 sm:grid-cols-[6.5rem_1fr] sm:gap-4">
      <h3 className="pt-3 font-[family-name:var(--font-display)] text-[15px]">{title}</h3>
      <div className="flex items-start gap-2 rounded-2xl border-2 border-line bg-white p-3.5">
        <div className="min-w-0 flex-1 text-[14px] leading-relaxed">{children}</div>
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
    <div className="flex flex-col gap-4">
      <div className="rounded-[var(--radius-blob)] border-2 border-line bg-paper/90 shadow-[var(--shadow-soft)]">
        <div className="rounded-t-[calc(var(--radius-blob)-2px)] bg-mint-soft px-4 py-3">
          <p className="font-[family-name:var(--font-display)] text-[17px]">해결 가이드 리포트</p>
        </div>
        <div className="flex flex-col gap-3 p-4">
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
            <p className="mt-2 rounded-xl bg-lemon-soft px-2.5 py-1.5 text-[13px]">확인하기 · {r.guide.check}</p>
          </Section>
        </div>
      </div>
      <details className="rounded-[22px] border-2 border-line bg-paper/80 p-4">
        <summary className="cursor-pointer font-[family-name:var(--font-display)] text-[15px]">AI가 거친 단계 보기</summary>
        <div className="mt-3">
          <AgentSteps steps={card.steps} />
        </div>
      </details>
    </div>
  );
}
