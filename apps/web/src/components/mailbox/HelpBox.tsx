"use client";

import { useState } from "react";
import { api } from "@/lib/api";
import type { HelpCandidate } from "@/lib/api/types";
import { shortDate } from "@/lib/format";
import { useHelpRequests, useRespondHelp, useResolveHelp, useSendHelp } from "@/lib/hooks/queries";
import { Avatar } from "../ui/Avatar";
import { Card } from "../ui/Card";
import { Pill } from "../ui/Pill";
import { ErrorBox, Loading } from "../ui/States";

const STATUS = { pending: "답 기다리는 중", accepted: "수락됨", declined: "거절됨", resolved: "해결 완료" } as const;

export function HelpBox() {
  const { data, isPending, error } = useHelpRequests();
  const respond = useRespondHelp();
  const resolve = useResolveHelp();
  const send = useSendHelp();
  const [topic, setTopic] = useState("");
  const [cands, setCands] = useState<HelpCandidate[] | null>(null);
  const [sentTo, setSentTo] = useState<string | null>(null);

  if (isPending) return <Loading />;
  if (error) return <ErrorBox error={error} />;

  const received = data?.filter((h) => h.direction === "received") ?? [];
  const sent = data?.filter((h) => h.direction === "sent") ?? [];

  return (
    <div className="flex flex-col gap-5">
      <section>
        <h2 className="font-[family-name:var(--font-display)] text-[18px]">막힌 일이 있나요?</h2>
        <Card className="mt-2">
          <label className="flex flex-col gap-1.5">
            <span className="text-[14px] text-ink-soft">주제만 적어 주세요. 동료에게는 원문 대신 이 주제만 보여요.</span>
            <input
              className="w-full rounded-2xl border-2 border-line bg-paper px-4 py-3 text-[16px] outline-none focus:border-pink"
              value={topic}
              onChange={(e) => { setTopic(e.target.value); setCands(null); setSentTo(null); }}
              placeholder="예: PG사 테스트 서버 응답 지연"
            />
          </label>
          <button type="button" className="candy candy-lemon w-full mt-3" disabled={topic.trim().length < 2} onClick={async () => setCands(await api.helpCandidates(topic))}>
            해결해 본 동료 찾기
          </button>
          {cands && !sentTo && (
            <ul className="mt-3 flex flex-col gap-2">
              {cands.map((c) => (
                <li key={c.userId} className="flex items-center gap-2.5 rounded-2xl bg-cream p-2.5">
                  <Avatar name={c.name} id={c.userId} size={34} />
                  <span className="flex-1 min-w-0">
                    <span className="block font-[family-name:var(--font-display)]">{c.name}</span>
                    <span className="block text-[12px] text-ink-soft">{c.reason}</span>
                  </span>
                  <button type="button" className="candy !min-h-10 !px-4 !text-[15px]" onClick={() => send.mutate({ to: c.userId, topic }, { onSuccess: () => setSentTo(c.name) })}>
                    요청
                  </button>
                </li>
              ))}
            </ul>
          )}
          {sentTo && <p className="mt-3 text-[14px] anim-pop">{sentTo}님 우체통으로 보냈어요. 수락하면 이후 대화는 두 분이 편하게 하세요.</p>}
        </Card>
      </section>

      <section>
        <h2 className="font-[family-name:var(--font-display)] text-[18px]">받은 요청</h2>
        <ul className="mt-2 flex flex-col gap-2">
          {received.length === 0 && <li className="text-[14px] text-ink-soft">받은 요청이 없어요</li>}
          {received.map((h) => (
            <li key={h.id}>
              <Card>
                <div className="flex items-center gap-2.5">
                  <Avatar name={h.otherUser.name} id={h.otherUser.id} size={34} />
                  <span className="flex-1"><b className="font-[family-name:var(--font-display)] font-normal">{h.otherUser.name}</b>님이 도움을 청했어요</span>
                  <Pill tone={h.status === "pending" ? "lemon" : "gray"}>{STATUS[h.status]}</Pill>
                </div>
                <p className="text-[14px] mt-2">주제 · {h.topic}</p>
                {h.status === "pending" && (
                  <div className="mt-3 flex gap-2">
                    <button type="button" className="candy candy-white flex-1" onClick={() => respond.mutate({ id: h.id, accept: false })}>거절</button>
                    <button type="button" className="candy candy-mint flex-1" onClick={() => respond.mutate({ id: h.id, accept: true })}>수락</button>
                  </div>
                )}
              </Card>
            </li>
          ))}
        </ul>
      </section>

      <section>
        <h2 className="font-[family-name:var(--font-display)] text-[18px]">보낸 요청</h2>
        <ul className="mt-2 flex flex-col gap-2">
          {sent.length === 0 && <li className="text-[14px] text-ink-soft">보낸 요청이 없어요</li>}
          {sent.map((h) => (
            <li key={h.id}>
              <Card>
                <div className="flex items-center justify-between gap-2">
                  <span>{h.otherUser.name}님께 · {shortDate(h.createdAt)}</span>
                  <Pill tone={h.status === "resolved" ? "pink" : h.status === "accepted" ? "mint" : "gray"}>{STATUS[h.status]}</Pill>
                </div>
                <p className="text-[14px] mt-1">주제 · {h.topic}</p>
                {h.status === "accepted" && (
                  <button type="button" className="candy w-full mt-3" onClick={() => resolve.mutate(h.id)}>
                    도움받아 해결했어요
                  </button>
                )}
                {h.status === "resolved" && <p className="text-[13px] text-ink-soft mt-2">내 정원에 {h.otherUser.name}님 이름의 꽃이 피었어요</p>}
              </Card>
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}
