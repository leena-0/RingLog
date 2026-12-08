"use client";

import { useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { notFound, useRouter } from "next/navigation";
import { useState } from "react";
import { Avatar } from "@/components/ui/Avatar";
import { Card } from "@/components/ui/Card";
import { Pill, type Tone } from "@/components/ui/Pill";
import { api, API_MODE } from "@/lib/api";
import type { ItemType, JournalResult, ParsedItem } from "@/lib/api/types";
import { percent, shortDate } from "@/lib/format";
import { SCENARIOS } from "@/lib/mock/scenarios";
import { USERS } from "@/lib/mock/seed";

const TYPE: Record<ItemType, { label: string; tone: Tone }> = {
  done: { label: "수행", tone: "mint" },
  plan: { label: "계획", tone: "sky" },
  blocker: { label: "어려움", tone: "pink" },
  other: { label: "기타", tone: "lavender" },
  resolution: { label: "해결", tone: "lemon" },
};

function resultPill(it: ParsedItem) {
  if (it.status === "confirmed") return <Pill tone="mint">→ {it.goalTitle} {it.confidence !== null && percent(it.confidence)}</Pill>;
  if (it.status === "pending") return <Pill tone="lemon">우체통 확인 {it.confidence !== null && percent(it.confidence)}</Pill>;
  if (it.status === "out_of_goal") return <Pill tone="gray">목표 밖 업무</Pill>;
  return <Pill tone="gray">작업일 아님</Pill>;
}

/**
 * 시연 도구. mock 모드에서는 시나리오 일지를 '올린 것처럼' 처리해 결과를 보여준다.
 * live 모드에서는 같은 원문을 Slack 일지 채널에 직접 올리면 된다.
 */
/** 시연 도구는 mock 모드 전용이다. 운영(live)에서는 시드 사용자 이름이 드러나지 않게 없는 화면으로 둔다 */
export default function DemoPage() {
  if (API_MODE === "live") notFound();
  return <Demo />;
}

function Demo() {
  const router = useRouter();
  const qc = useQueryClient();
  const [results, setResults] = useState<Record<string, JournalResult>>({});
  const [busy, setBusy] = useState<string | null>(null);

  const post = async (id: string) => {
    setBusy(id);
    const r = await api.postDemoJournal(id);
    setResults((m) => ({ ...m, [id]: r }));
    qc.invalidateQueries();
    setBusy(null);
  };

  const viewAs = async (userId: number) => {
    await api.loginAs(userId);
    qc.clear();
    router.push("/");
  };

  return (
    <main className="mx-auto max-w-md lg:max-w-3xl min-h-dvh px-5 pt-safe pb-16">
      <div className="flex items-center justify-between min-h-11">
        <Link href="/" className="text-[15px] text-ink-soft">← 마을</Link>
        {API_MODE === "mock" && (
          <button
            type="button"
            className="text-[14px] text-ink-soft underline min-h-11"
            onClick={async () => {
              await api.resetDemo();
              setResults({});
              qc.invalidateQueries();
            }}
          >
            시드로 되돌리기
          </button>
        )}
      </div>
      <h1 className="font-[family-name:var(--font-display)] text-[28px]">시연 도구</h1>
      <p className="text-[14px] text-ink-soft mt-1 leading-relaxed">
        {API_MODE === "mock"
          ? "시나리오 일지를 Slack에 올린 것처럼 처리해요. 결과를 본 뒤 그 사람의 마을로 가서 건물이 어떻게 바뀌었는지 확인하세요."
          : "live 모드예요. 아래 원문을 Slack 일지 채널에 그대로 올린 뒤 마을을 새로고침하세요. API 서버가 Slack 이벤트(POST /slack/events)로 받아요. 놓친 메시지는 백엔드에서 uv run python -m app.slack backfill로 채워요."}
      </p>

      <ol className="mt-5 flex flex-col gap-5">
        {SCENARIOS.map((s, i) => {
          const user = USERS.find((u) => u.id === s.userId)!;
          const r = results[s.id];
          return (
            <li key={s.id}>
              <Card>
                <p className="text-[13px] text-ink-soft">시나리오 {i + 1} · {shortDate(s.date)}</p>
                <h2 className="font-[family-name:var(--font-display)] text-[19px] leading-snug">{s.title}</h2>

                <div className="mt-3 flex gap-2.5">
                  <Avatar name={user.name} id={user.id} color={user.color} size={36} />
                  <div className="min-w-0 flex-1">
                    <p className="text-[13px]"><b>{user.name}</b> <span className="text-ink-soft">#업무일지</span></p>
                    <pre className="mt-1 whitespace-pre-wrap break-words rounded-2xl bg-cream p-3 text-[13px] leading-relaxed font-[family-name:var(--font-body)]">{s.rawText}</pre>
                  </div>
                </div>

                {API_MODE === "mock" && (
                  <button type="button" className="candy candy-lemon w-full mt-3" disabled={busy === s.id} onClick={() => post(s.id)}>
                    {busy === s.id ? "AI가 읽는 중…" : r ? "다시 올려 보기" : "Slack에 올리기"}
                  </button>
                )}

                {r && (
                  <div className="mt-4 anim-pop">
                    <h3 className="font-[family-name:var(--font-display)] text-[16px]">AI 처리 결과</h3>
                    <ul className="mt-2 flex flex-col gap-2">
                      {r.items.map((it, k) => (
                        <li key={k} className="rounded-2xl border-2 border-line p-2.5">
                          <div className="flex flex-wrap gap-1.5"><Pill tone={TYPE[it.type].tone}>{TYPE[it.type].label}</Pill>{resultPill(it)}</div>
                          <p className="text-[14px] mt-1 leading-snug">
                            {it.parentText && <span className="text-ink-soft">{it.parentText} › </span>}
                            {it.text}
                          </p>
                        </li>
                      ))}
                    </ul>
                    {r.skippedEmpty > 0 && <p className="text-[13px] text-ink-soft mt-2">빈 항목 {r.skippedEmpty}개(&lsquo;1.&rsquo;만 있는 칸)는 뽑지 않았어요.</p>}
                    {r.notes.length > 0 && (
                      <div className="mt-3 rounded-2xl bg-mint-soft p-3 text-[14px]">
                        {r.notes.map((n) => <p key={n}>• {n}</p>)}
                      </div>
                    )}
                    <button type="button" className="candy w-full mt-3" onClick={() => viewAs(s.userId)}>
                      {user.name}의 마을 보기
                    </button>
                  </div>
                )}

                <details className="mt-3">
                  <summary className="cursor-pointer text-[14px] text-ink-soft min-h-11 flex items-center">확인할 장면</summary>
                  <ul className="text-[14px] leading-relaxed flex flex-col gap-1">
                    {s.checks.map((c) => <li key={c}>• {c}</li>)}
                  </ul>
                </details>
              </Card>
            </li>
          );
        })}
      </ol>
    </main>
  );
}
