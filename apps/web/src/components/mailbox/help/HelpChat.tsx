"use client";

import clsx from "clsx";
import { useIsMutating, useMutationState } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import type { HelpCardDetail, HelpTarget } from "@/lib/api/types";
import { helpMutationKey, useHelpCardActions, type HelpSend } from "@/lib/hooks/queries";
import { Agent } from "../../ui/Agent";
import { AgentSteps } from "./AgentSteps";
import { SolutionPicker } from "./SolutionPicker";

/** 답 한 번에 보낼 수 있는 글자 수 (API help_agent.MESSAGE_MAX와 같은 값) */
const MESSAGE_MAX = 500;

type StageState = "done" | "active" | "todo";
interface Stage { title: string; desc: string; state: StageState; targets?: HelpTarget[]; note?: string }

const TARGET_STAGES: { key: HelpTarget["group"]; title: string; desc: string }[] = [
  { key: "blocker", title: "막힌 점 파악", desc: "어디서 무엇이 막혔는지" },
  { key: "detail", title: "상황 자세히", desc: "기간·대상·쓰는 기술 같은 배경" },
  { key: "task", title: "내 담당 업무", desc: "내가 맡은 일과 지금까지 한 것" },
];

/** 대화 → 정리 → 해결 경험 찾기 → 고르기까지 지금 어디인지. 앞 단계가 다 끝나야 다음 단계가 '지금'이 된다 */
function stagesOf(card: HelpCardDetail, finding: boolean, choosing: boolean): Stage[] {
  const stages: Stage[] = TARGET_STAGES.map(({ key, title, desc }) => {
    const targets = card.targets.filter((t) => t.group === key);
    const need = targets.filter((t) => t.required);
    const done = need.length ? need.every((t) => t.done) : targets.some((t) => t.done);
    return { title, desc, targets, state: done ? "done" : "todo" };
  });
  const found = card.status === "choosing" || card.status === "reported";
  stages.push({
    title: "비슷한 해결 경험 찾기",
    desc: "동료들이 비슷한 일을 어떻게 풀었는지",
    state: found ? "done" : "todo",
    note: found ? `${card.solutions.length}개 찾았어요` : finding ? "찾는 중…" : card.ready ? "준비됐어요. 언제든 찾을 수 있어요" : undefined,
  });
  stages.push({
    title: "해결 방법 고르기",
    desc: "가장 맞는 방법을 골라 가이드로",
    state: card.status === "reported" ? "done" : "todo",
    note: choosing ? "가이드를 쓰는 중…" : undefined,
  });
  const current = stages.findIndex((s) => s.state !== "done");
  if (current >= 0) stages[current].state = "active";
  return stages;
}

/** 오른쪽 진행 보드: 단계마다 무엇이 채워졌는지 바로 색으로 보인다 */
function SummaryBoard({ card, finding, choosing }: { card: HelpCardDetail; finding: boolean; choosing: boolean }) {
  const stages = stagesOf(card, finding, choosing);
  const need = card.targets.filter((t) => t.required);
  const filled = need.filter((t) => t.done).length;
  const pct = need.length ? Math.round((filled / need.length) * 100) : 0;
  return (
    <div className="cozy-card p-5">
      <h2 className="text-[16px] font-bold text-[#3b3226]">링링이가 정리한 내용</h2>
      <div className="mt-2 h-2 overflow-hidden rounded-full bg-[#efe6d4]" role="progressbar" aria-valuemin={0} aria-valuemax={100} aria-valuenow={pct} aria-label="정리된 정도">
        <div className="h-full rounded-full bg-[linear-gradient(90deg,#9cc274,#6f8f5e)] transition-[width] duration-500" style={{ width: `${pct}%` }} />
      </div>
      <ol className="mt-4" aria-label="해결 단계">
        {stages.map((s, i) => (
          <li key={s.title} className="relative flex gap-3 pb-4 last:pb-0">
            {i < stages.length - 1 && <span aria-hidden="true" className={clsx("absolute left-[11px] top-6 bottom-0 w-0.5", s.state === "done" ? "bg-[#9cc274]" : "bg-[#e8dcc6]")} />}
            <span aria-hidden="true" className={clsx(
              "relative z-[1] grid size-6 shrink-0 place-items-center rounded-full border-2 text-[11px] font-extrabold transition-colors",
              s.state === "done" ? "border-[#6f8f5e] bg-[#6f8f5e] text-white" : s.state === "active" ? "border-[#c99a63] bg-[#fff4df] text-[#7a5636] shadow-[0_0_0_4px_rgb(201_154_99_/_.18)]" : "border-[#e3d6c0] bg-white text-[#b3a48c]",
            )}>
              {s.state === "done" ? "✓" : i + 1}
            </span>
            <div className="min-w-0 flex-1">
              <p className={clsx("text-[14px] font-bold", s.state === "todo" ? "text-[#a3937a]" : "text-[#3b3226]")}>
                {s.title}{s.state === "active" && <span className="ml-1.5 rounded-full bg-[#fff4df] px-1.5 py-px text-[10.5px] font-bold text-[#a06a2c]">지금</span>}
              </p>
              <p className="text-[12px] text-[#8a7a64]">{s.desc}</p>
              {s.targets && s.targets.length > 0 && (
                <ul className="mt-1.5 flex flex-wrap gap-1">
                  {s.targets.map((t) => (
                    <li key={t.key} className={clsx(
                      "rounded-full border px-2 py-0.5 text-[12px] font-semibold transition-colors duration-300",
                      t.done ? "border-[#6f8f5e] bg-[#dcebcc] text-[#3f5a36]" : "border-[#e3d6c0] bg-white text-[#8a7a64]",
                    )}>
                      {t.done ? "✓ " : ""}{t.label}
                    </li>
                  ))}
                </ul>
              )}
              {s.note && <p className="mt-1 text-[12px] font-semibold text-[#6f8f5e]">{s.note}</p>}
            </div>
          </li>
        ))}
      </ol>
    </div>
  );
}

/** 카드를 눌렀는데 리포트가 아직 없으면: AI와 대화 → 해결 경험 찾기 → 하나 고르기 */
export function HelpChat({ card }: { card: HelpCardDetail }) {
  const { send, find, choose } = useHelpCardActions(card.id);
  const [text, setText] = useState("");
  const scroller = useRef<HTMLDivElement>(null);
  // 보내는 중인 답은 쿼리 캐시에서 읽는다. 화면을 나갔다 돌아와도 그대로 이어서 보인다.
  // 답이 오면 카드에 새 말이 먼저 들어가고, 아주 잠깐 뒤에 '보내는 중' 상태가 끝난다. 그 사이에 보낸 말과 생각 중 문구가
  // 새 답 아래에 한 번 더 번쩍이지 않도록, 보낼 때보다 말이 늘어났으면 이미 도착한 것으로 보고 숨긴다.
  const sending = useMutationState({
    filters: { mutationKey: helpMutationKey("send", card.id), status: "pending" },
    select: (m) => m.state.variables as HelpSend,
  }).at(-1);
  const pending = sending && card.messages.length <= sending.base ? sending.text : null;
  const finding = useIsMutating({ mutationKey: helpMutationKey("find", card.id) }) > 0;
  const choosingNow = useIsMutating({ mutationKey: helpMutationKey("choose", card.id) }) > 0;
  const choosing = card.status === "choosing";
  const lastIsReadyNote = card.messages.at(-1)?.text.includes("찾아볼게요");

  // 대화 상자 안에서만 맨 아래로 (페이지 전체는 움직이지 않는다)
  useEffect(() => {
    const el = scroller.current;
    if (el) el.scrollTo({ top: el.scrollHeight, behavior: "smooth" });
  }, [card.messages.length, pending, choosing, finding]);

  const submit = () => {
    const t = text.trim();
    if (!t || sending) return;
    setText("");
    send.mutate({ text: t, base: card.messages.length });
  };

  const error = send.error ?? find.error ?? choose.error;

  return (
    <div className="flex flex-col gap-5 lg:grid lg:grid-cols-[minmax(0,1fr)_20rem] lg:items-start lg:gap-6">
      <section aria-label="AI와 대화" className="cozy-card flex h-[max(440px,calc(100dvh-16rem))] min-w-0 flex-col overflow-hidden">
        {/* 머리줄(링링이 · 해결 도우미)은 두지 않는다. 답을 쓰는 중이면 대화 안에 입력 중 표시가, 경험을 찾는 중이면 아래 단계 표시가 알려 준다 */}

        <div ref={scroller} className="chat-scroll min-h-0 flex-1 overflow-y-auto px-4 py-5 sm:px-5">
          <ul className="flex flex-col gap-3.5">
            {card.messages.map((m) => (
              <li key={m.id} className={clsx("flex gap-2", m.role === "user" ? "items-end justify-end" : "items-start")}>
                {m.role === "assistant" && <span className="shrink-0" aria-label="AI 도우미"><Agent pose="avatar" size={32} /></span>}
                <p className={clsx("chat-bubble", m.role === "assistant" ? "chat-bubble-ai" : "chat-bubble-me")}>{m.text}</p>
              </li>
            ))}
            {pending && (
              <>
                <li className="flex justify-end"><p className="chat-bubble chat-bubble-me opacity-75">{pending}</p></li>
                <li className="flex items-start gap-2" role="status">
                  <Agent pose="avatar" size={32} />
                  <p className="chat-bubble chat-bubble-ai"><ThinkingText turn={card.messages.filter((m) => m.role === "user").length} /></p>
                </li>
              </>
            )}
          </ul>

          {(choosing || finding) && (
            <div className="mt-6 rounded-2xl border border-[#eee3cf] bg-[#fffaf0] p-4">
              <AgentSteps
                steps={card.steps.filter((s) => s.name !== "대화 시작")}
                running={finding ? "내 상황과 비슷한 동료 해결 경험을 찾는 중…" : choosingNow ? "고른 방법으로 해결 가이드를 쓰는 중…" : undefined}
              />
              {choosing && (
                <div className="mt-4">
                  <SolutionPicker solutions={card.solutions} busy={choosingNow} onChoose={(id) => choose.mutate(id)} />
                </div>
              )}
            </div>
          )}
        </div>

        {error && <p className="px-5 pb-1 text-[13px] text-pink-deep" role="alert">잠시 문제가 생겼어요. 다시 시도해 주세요.</p>}

        {!choosing && (
          <footer className="flex flex-col gap-2.5 border-t border-[#eee3cf] bg-[#fffaf0] px-4 py-3 sm:px-5">
            {card.ready && !finding && (
              <button type="button" className={clsx("candy w-full", lastIsReadyNote ? "candy-wood" : "candy-white")} onClick={() => find.mutate()}>
                {lastIsReadyNote ? "동료 해결 경험 찾기 →" : "이 정도면 됐어요, 바로 찾아 주세요"}
              </button>
            )}
            {!lastIsReadyNote && !finding && (
              <form className="chat-composer" onSubmit={(e) => { e.preventDefault(); submit(); }}>
                <label className="sr-only" htmlFor="help-input">AI에게 답하기</label>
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
                  rows={1}
                  maxLength={MESSAGE_MAX}
                  aria-describedby="help-count"
                  placeholder="편하게 적어 주세요. 한 번에 여러 개를 답해도 돼요."
                  className="max-h-32 min-h-11 flex-1 resize-none bg-transparent px-3 py-2.5 text-[15px] leading-relaxed outline-none placeholder:text-[#b3a48c] [field-sizing:content]"
                />
                <button type="submit" aria-label="보내기" className="candy candy-wood candy-icon" disabled={!text.trim() || Boolean(sending)}>
                  <svg viewBox="0 0 24 24" className="size-5" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M5 12h14M13 6l6 6-6 6" /></svg>
                </button>
              </form>
            )}
            {/* 글자 수만 보여 준다 (Enter로 보내기 안내는 두지 않는다). 다 채우면 나눠 보내라고 알린다 */}
            {!lastIsReadyNote && !finding && (
              <p id="help-count" className={clsx("text-right text-[11.5px]", text.length >= MESSAGE_MAX ? "text-pink-deep" : "text-[#a3937a]")}>
                {text.length}/{MESSAGE_MAX}자{text.length >= MESSAGE_MAX ? " · 나눠서 보내 주세요" : ""}
              </p>
            )}
          </footer>
        )}
      </section>

      <aside className="lg:sticky lg:top-4">
        <SummaryBoard card={card} finding={finding} choosing={choosingNow} />
      </aside>
    </div>
  );
}

/**
 * 링링이가 답을 쓰는 동안 점 세 개 대신 보여 주는 문구. 답마다 다른 문구를 차례로 하나씩 쓴다.
 * 링링이는 첫 질문 뒤로 최대 7번 답한다(api help_agent.MAX_TURNS 8번에서 첫 질문을 뺀 수)라서 7개를 둔다.
 * 혹시 더 길어지면 마지막 문구를 쓴다. 답은 최소 3초 뒤에 온다(REPLY_MIN_MS)
 */
const THINKING = [
  "말씀을 꼼꼼히 읽고 있어요",
  "내용을 정리하고 있어요",
  "답을 차근차근 쓰고 있어요",
  "빠진 부분이 없는지 살펴보고 있어요",
  "들려주신 내용을 한데 모으고 있어요",
  "앞에서 나눈 이야기와 맞춰 보고 있어요",
  "거의 다 정리했어요",
];
function ThinkingText({ turn }: { turn: number }) {
  return <span className="chat-thinking">{THINKING[Math.min(turn, THINKING.length - 1)]}</span>;
}
