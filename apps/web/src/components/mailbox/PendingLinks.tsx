"use client";

import { Agent } from "../ui/Agent";
import { Empty, ErrorBox, Loading } from "../ui/States";
import { percent } from "@/lib/format";
import type { ISODate } from "@/lib/api/types";

const DOW = ["일", "월", "화", "수", "목", "금", "토"];

/** 일지 날짜를 작은 달력 한 장으로: 위에 월, 가운데 큰 날짜, 아래 요일 */
function DateTile({ date }: { date: ISODate }) {
  const d = new Date(date + "T00:00:00Z");
  return (
    <time dateTime={date} className="date-tile" aria-label={`${d.getUTCMonth() + 1}월 ${d.getUTCDate()}일 (${DOW[d.getUTCDay()]}) 일지`}>
      <span className="date-tile-month" aria-hidden="true">{d.getUTCMonth() + 1}월</span>
      <span className="date-tile-day" aria-hidden="true">{d.getUTCDate()}</span>
      <span className="date-tile-dow" aria-hidden="true">{DOW[d.getUTCDay()]}</span>
    </time>
  );
}
import { usePendingLinks, useResolveLink } from "@/lib/hooks/queries";

/** AI가 확신하지 못한 연결만 여기로 온다. 답하기 전에는 작업일에 넣지 않는다. */
export function PendingLinks() {
  const { data, isPending, error } = usePendingLinks();
  const resolve = useResolveLink();
  if (isPending) return <Loading />;
  if (error) return <ErrorBox error={error} />;
  if (!data?.length) return <Empty>확인할 연결이 없어요. AI가 모두 자신 있게 연결했어요.</Empty>;

  return (
    <div className="grid gap-6">
      {/* 해결 노트와 같이 목록 위에 링링이(왼쪽)와 말풍선(오른쪽)을 한 줄로 둔다 */}
      <aside aria-label="링링이의 안내" className="flex items-center gap-3 sm:gap-4">
        <Agent pose="arms" size={132} alt="링링이" className="agent-hop h-auto w-20 shrink-0 sm:w-24 lg:w-28" />
        <div className="ringring-bubble min-w-0 flex-1">
          <p className="font-bold text-[#3b3226]">한 번만 골라 주면 저도 배워요!</p>
          <p className="mt-1.5 text-[13.5px] leading-6 text-[#6b5a46] break-keep text-pretty">헷갈리는 일지만 여기서 여쭤봐요. 골라 준 답은 다음 분류 때 예시로 쓰고, 고르기 전에는 작업일에 넣지 않아요.</p>
        </div>
      </aside>
      <section aria-label="확인 필요">
        <p className="mb-2 px-1 text-[13px] text-ink-soft">어느 목표인지 골라 줄 일지 <b className="text-ink">{data.length}</b></p>
        <ul className="flex flex-col gap-3">
          {data.map((p) => {
            const top = Math.max(0, ...p.candidates.map((c) => c.confidence));
            return (
              <li key={p.linkId}>
                <article className="letter-card">
                  <DateTile date={p.date} />
                  <div className="min-w-0">
                    <div className="flex items-start justify-between gap-3">
                      <p className="text-[16px] font-semibold leading-snug text-ink">&ldquo;{p.text}&rdquo;</p>
                      {p.slackPermalink && (
                        <a href={p.slackPermalink} target="_blank" rel="noreferrer" className="news-action shrink-0 whitespace-nowrap">Slack 원문 ↗</a>
                      )}
                    </div>
                    {p.parentText && <p className="mt-1 text-[13px] text-ink-soft">묶음 · {p.parentText}</p>}
                    <p className="mt-1.5 text-[13px] text-ink-soft">
                      {p.candidates.length > 1 ? "비슷한 목표가 여럿이라 골라 주세요." : `확신이 ${percent(top)}로 낮아서 여쭤봐요.`}
                    </p>
                  </div>
                  {/* 고르는 버튼: 넓은 화면에서는 글 아래, 좁은 화면에서는 카드 너비 전체 */}
                  <div className="col-span-2 flex flex-col gap-2 sm:col-span-1 sm:col-start-2 sm:flex-row sm:flex-wrap">
                      {p.candidates.map((c) => (
                        <button
                          key={c.goalId}
                          type="button"
                          className="letter-choice"
                          disabled={resolve.isPending}
                          onClick={() => resolve.mutate({ linkId: p.linkId, goalId: c.goalId })}
                        >
                          <span className="min-w-0 flex-1 truncate font-semibold sm:flex-none">{c.title}</span>
                          <span className="letter-meter" aria-hidden="true">
                            <span style={{ width: `${Math.round(c.confidence * 100)}%` }} />
                          </span>
                          <span className="w-9 text-right text-[12px] text-ink-soft"><span className="sr-only">AI 확신 </span>{percent(c.confidence)}</span>
                        </button>
                      ))}
                      <button type="button" className="letter-choice is-plain" disabled={resolve.isPending} onClick={() => resolve.mutate({ linkId: p.linkId, goalId: null })}>
                        목표 밖 업무예요
                      </button>
                  </div>
                </article>
              </li>
            );
          })}
        </ul>
      </section>
    </div>
  );
}
