"use client";

import clsx from "clsx";
import { useEffect, useRef, useState } from "react";
import type { HelpCardDetail, HelpTarget } from "@/lib/api/types";
import { useHelpCardActions } from "@/lib/hooks/queries";
import { Agent } from "../../ui/Agent";
import { AgentSteps } from "./AgentSteps";
import { SolutionPicker } from "./SolutionPicker";

/** 답 한 번에 보낼 수 있는 글자 수 (API help_agent.MESSAGE_MAX와 같은 값) */
const MESSAGE_MAX = 500;

const GROUPS: { key: HelpTarget["group"]; title: string }[] = [
  { key: "blocker", title: "막힌 점" },
  { key: "detail", title: "상세 정보" },
  { key: "task", title: "담당 업무" },
];

/** AI가 대화에서 정리한 항목. 무엇이 채워졌는지 옆에서 바로 보인다. */
function TargetChecklist({ targets }: { targets: HelpTarget[] }) {
  return (
    <div className="flex flex-col gap-3">
      {GROUPS.map((g) => (
        <div key={g.key}>
          <p className="text-[12px] font-semibold text-ink-soft">{g.title}</p>
          <ul className="mt-1 flex flex-wrap gap-1">
            {targets
              .filter((t) => t.group === g.key)
              .map((t) => (
                <li
                  key={t.key}
                  className={clsx(
                    "rounded-full border px-2 py-0.5 text-[12px]",
                    t.done ? "border-mint-deep/40 bg-mint-soft" : "border-line bg-white text-ink-soft",
                  )}
                >
                  {t.done ? "✓ " : t.required ? "• " : ""}
                  {t.label}
                </li>
              ))}
          </ul>
        </div>
      ))}
      <p className="text-[11px] text-ink-soft">• 표시는 꼭 필요한 항목이에요.</p>
    </div>
  );
}

/** 카드를 눌렀는데 리포트가 아직 없으면: AI와 대화 → 해결 경험 찾기 → 하나 고르기 */
export function HelpChat({ card }: { card: HelpCardDetail }) {
  const { send, find, choose } = useHelpCardActions(card.id);
  const [text, setText] = useState("");
  const [pending, setPending] = useState<string | null>(null);
  const end = useRef<HTMLDivElement>(null);
  const choosing = card.status === "choosing";
  const lastIsReadyNote = card.messages.at(-1)?.text.includes("찾아볼게요");

  useEffect(() => {
    end.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [card.messages.length, pending, choosing]);

  const submit = () => {
    const t = text.trim();
    if (!t || send.isPending) return;
    setPending(t);
    setText("");
    send.mutate(t, { onSettled: () => setPending(null) });
  };

  const error = send.error ?? find.error ?? choose.error;

  return (
    <div className="flex flex-col gap-8 lg:grid lg:grid-cols-[minmax(0,1fr)_17rem] lg:items-start lg:gap-10">
      <section aria-label="AI와 대화" className="min-w-0">
        <div className="mb-5 border-b border-[#d9d9ca] pb-3"><p className="detail-kicker">CONVERSATION</p><h2 className="detail-section-title mt-1">막힌 일 함께 풀기</h2></div>
        <ul className="flex flex-col gap-4">
          {card.messages.map((m) => (
            <li key={m.id} className={clsx("flex gap-2", m.role === "user" && "justify-end")}>
              {m.role === "assistant" && (
                <span className="mt-1 shrink-0" aria-label="AI 도우미">
                  <Agent pose="avatar" size={38} />
                </span>
              )}
              <p
                className={clsx(
                  "max-w-[85%] whitespace-pre-line rounded-xl px-3.5 py-2.5 text-[15px] leading-relaxed",
                  m.role === "assistant" ? "border border-[#d9dfcf] bg-[#fffdf8]" : "bg-[var(--color-leaf-soft)]",
                )}
              >
                {m.text}
              </p>
            </li>
          ))}
          {pending && (
            <>
              <li className="flex justify-end">
                <p className="max-w-[85%] whitespace-pre-line rounded-xl bg-[var(--color-leaf-soft)] px-3.5 py-2.5 text-[15px] opacity-70">{pending}</p>
              </li>
              <li className="flex gap-2" role="status">
                <Agent pose="avatar" size={38} />
                <p className="rounded-xl border border-[#d9dfcf] bg-[#fffdf8] px-3.5 py-2.5 text-[15px] text-ink-soft">정리하는 중…</p>
              </li>
            </>
          )}
        </ul>

        {(choosing || find.isPending) && (
          <div className="mt-6 border-t border-[#d9d9ca] pt-5">
            <AgentSteps
              steps={card.steps.filter((s) => s.name !== "대화 시작")}
              running={find.isPending ? "내 상황과 비슷한 동료 해결 경험을 찾는 중…" : choose.isPending ? "고른 방법으로 해결 가이드를 쓰는 중…" : undefined}
            />
            {choosing && (
              <div className="mt-4">
                <SolutionPicker solutions={card.solutions} busy={choose.isPending} onChoose={(id) => choose.mutate(id)} />
              </div>
            )}
          </div>
        )}

        {error && <p className="mt-3 text-[13px] text-pink-deep" role="alert">잠시 문제가 생겼어요. 다시 시도해 주세요.</p>}

        {!choosing && (
          <div className="mt-6 flex flex-col gap-3 border-t border-[#d9d9ca] pt-5">
            {card.ready && !find.isPending && (
              <button type="button" className={clsx("candy", lastIsReadyNote ? "candy-mint" : "candy-white")} onClick={() => find.mutate()}>
                {lastIsReadyNote ? "동료 해결 경험 찾기" : "이 정도면 됐어요, 바로 찾아 주세요"}
              </button>
            )}
            {!lastIsReadyNote && !find.isPending && (
              <div>
                <form
                  className="flex items-end gap-2"
                  onSubmit={(e) => {
                    e.preventDefault();
                    submit();
                  }}
                >
                  <label className="sr-only" htmlFor="help-input">
                    AI에게 답하기
                  </label>
                  <textarea
                    id="help-input"
                    value={text}
                    onChange={(e) => setText(e.target.value)}
                    onKeyDown={(e) => {
                      if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
                        e.preventDefault();
                        submit();
                      }
                    }}
                    rows={2}
                    maxLength={MESSAGE_MAX}
                    aria-describedby="help-count"
                    placeholder="편하게 적어 주세요. 한 번에 여러 개를 답해도 돼요."
                    className="min-h-12 flex-1 resize-none rounded-xl border border-[#cdd3c4] bg-[#fffdf8] px-3.5 py-2.5 text-[15px] outline-none focus:border-[var(--color-leaf-deep)]"
                  />
                  <button type="submit" className="candy candy-mint !min-h-12 !px-5" disabled={!text.trim() || send.isPending}>
                    보내기
                  </button>
                </form>
                <p id="help-count" className={clsx("mt-1 text-right text-xs", text.length >= MESSAGE_MAX ? "text-pink-deep" : "text-ink-soft")}>
                  {text.length}/{MESSAGE_MAX}자{text.length >= MESSAGE_MAX ? " · 한 번에 보낼 수 있는 만큼 다 썼어요. 나눠서 보내 주세요" : ""}
                </p>
              </div>
            )}
          </div>
        )}
        <div ref={end} />
      </section>

      <aside className="border-t border-[var(--color-leaf-line)] pt-4 lg:sticky lg:top-4 lg:border-t-0 lg:border-l lg:pl-6">
        <p className="detail-kicker">LIVE SUMMARY</p><p className="mt-1 font-semibold">AI가 정리한 내용</p>
        <p className="mb-3 text-[12px] text-ink-soft">이 내용으로 비슷한 해결 경험을 찾아요.</p>
        <TargetChecklist targets={card.targets} />
      </aside>
    </div>
  );
}
