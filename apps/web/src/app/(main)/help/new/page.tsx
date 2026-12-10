"use client";

import clsx from "clsx";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { ClipText } from "@/components/ui/ClipText";
import { Agent } from "@/components/ui/Agent";
import { TopBar } from "@/components/ui/TopBar";
import { useCreateHelpCard, useVillage } from "@/lib/hooks/queries";

/** 이렇게 적으면 된다는 예시. 누르면 입력 칸에 들어간다 */
const EXAMPLES = ["배포 후 에러가 계속 나요", "API 응답이 너무 느려요", "문서 목차를 못 정하겠어요"];
const TITLE_MAX = 50;

/**
 * 새 해결 노트. 채팅 앱의 '새 대화' 첫 화면처럼 링링이가 묻고,
 * 막힌 업무 한 줄 + 관련 목표(선택)만 받아 바로 대화로 넘어간다.
 */
export default function NewHelpNotePage() {
  const router = useRouter();
  const village = useVillage();
  const create = useCreateHelpCard();
  const [title, setTitle] = useState("");
  const [goalId, setGoalId] = useState<number | null>(null);
  const goals = village.data?.goals.filter((g) => g.stage !== "completed") ?? [];
  const ready = title.trim() !== "" && !create.isPending; // 한 글자라도 쓰면 시작할 수 있다

  const start = () => {
    if (!ready) return;
    create.mutate({ title: title.trim(), goalId }, { onSuccess: (card) => router.replace(`/help/${card.id}`) });
  };

  return (
    <main>
      <TopBar title="새 해결 노트" back="/help" />
      <form className="newnote mx-5 lg:mx-auto lg:w-full" onSubmit={(e) => { e.preventDefault(); start(); }}>
        {/* 링링이가 먼저 묻는다. 해결 노트 목록과 같은 말풍선(왼쪽 뾰족한 꼬리가 링링이를 가리킨다) */}
        <div className="flex items-center gap-3 sm:gap-4">
          <Agent pose="arms" size={84} className="agent-hop shrink-0" />
          {/* 말풍선은 링링이 옆 남은 너비를 다 써서 오른쪽 끝이 아래 입력칸과 맞는다 */}
          <div className="ringring-bubble min-w-0 flex-1">
            <p className="font-bold text-[#3b3226]">어떤 업무에서 막혔나요?</p>
            <p className="mt-1.5 text-[13.5px] leading-6 text-[#6b5a46] break-keep text-pretty">한 줄이면 충분해요. 노트의 제목이 되고, 자세한 상황은 제가 대화로 여쭤볼게요.</p>
          </div>
        </div>

        <label htmlFor="newnote-title" className="cozy-label mt-7 block">막힌 업무</label>
        <div className="newnote-input mt-2">
          <input
            id="newnote-title"
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            maxLength={TITLE_MAX}
            autoComplete="off" // 브라우저가 예전에 쓴 제목을 아래에 띄우지 않게
            autoFocus
            placeholder="예: PG 테스트 서버 결제 승인 타임아웃"
            className="min-h-14 w-full bg-transparent px-5 text-[16px] text-[#3b3226] outline-none placeholder:text-[#b3a48c]"
          />
          <span className="shrink-0 pr-5 text-[12px] tabular-nums text-[#a3937a]" aria-hidden="true">{title.length}/{TITLE_MAX}</span>
        </div>
        {/* 한 줄에 다 보이게. 좁은 화면에서는 옆으로 밀어서 본다 */}
        <div className="newnote-examples mt-2.5">
          <span className="mr-1 shrink-0 text-[12px] font-semibold text-[#a3937a]">이렇게 적어도 돼요</span>
          {EXAMPLES.map((ex) => (
            <button key={ex} type="button" className="newnote-chip" onClick={() => setTitle(ex)}>{ex}</button>
          ))}
        </div>

        <fieldset className="mt-7">
          <legend className="cozy-label">관련 목표 <small>(선택)</small></legend>
          <p className="cozy-hint mt-0.5">어떤 목표의 일인지 골라 두면 노트 목록에서 함께 보여요.</p>
          {/* 같은 너비 칸으로 나눠 양 끝을 위 입력칸과 맞춘다. 칸보다 긴 목표 이름은 …로 줄이고, 잘린 것만 마우스를 올리면 전체 이름을 보여 준다.
              휴대폰은 한 줄에 한 칸씩 넓게 써서 이름이 잘 잘리지 않게 한다 (손가락으로는 마우스를 올릴 수 없다) */}
          <div className="mt-2.5 grid grid-cols-1 gap-2 sm:grid-cols-3 lg:grid-cols-4" role="radiogroup" aria-label="관련 목표">
            {[{ id: null, title: "선택 안 함" }, ...goals.map((g) => ({ id: g.id as number | null, title: g.title }))].map((g) => (
              <button key={g.id ?? "none"} type="button" role="radio" aria-checked={goalId === g.id}
                className={clsx("newnote-goal", goalId === g.id && "is-on")} onClick={() => setGoalId(g.id)}>
                {goalId === g.id && <span aria-hidden="true" className="shrink-0">✓</span>}<ClipText text={g.title} className="truncate" />
              </button>
            ))}
          </div>
        </fieldset>

        {create.error && <p className="mt-4 text-[13px] text-pink-deep" role="alert">노트를 만들지 못했어요. 다시 시도해 주세요.</p>}
        <div className="mt-8 flex flex-col-reverse items-stretch gap-3 border-t border-[#eee3cf] pt-5 sm:flex-row sm:items-center sm:justify-between">
          <p className="text-[12px] text-[#8a7a64]">노트는 나만 볼 수 있어요. 동료의 경험은 익명으로 찾아요.</p>
          <button type="submit" className="candy candy-wood sm:min-w-56" disabled={!ready}>
            {create.isPending ? "노트를 만드는 중…" : "링링이와 이야기 시작 →"}
          </button>
        </div>
      </form>
    </main>
  );
}
