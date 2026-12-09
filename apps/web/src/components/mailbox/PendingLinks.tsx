"use client";

import { Empty, ErrorBox, Loading } from "../ui/States";
import { percent, shortDate } from "@/lib/format";
import { usePendingLinks, useResolveLink } from "@/lib/hooks/queries";

/** AI가 확신하지 못한 연결만 여기로 온다. 답하기 전에는 작업일에 넣지 않는다. */
export function PendingLinks() {
  const { data, isPending, error } = usePendingLinks();
  const resolve = useResolveLink();
  if (isPending) return <Loading />;
  if (error) return <ErrorBox error={error} />;
  if (!data?.length) return <Empty>확인할 연결이 없어요. AI가 모두 자신 있게 연결했어요.</Empty>;

  return (
    <section className="grid gap-8 lg:grid-cols-[minmax(0,1fr)_250px]">
    <div><div className="border-b border-[#d9d9ca] pb-3"><p className="detail-kicker">NEEDS YOUR EYE</p><h2 className="detail-section-title mt-1">분류를 기다리는 일지 <span className="text-[var(--color-leaf-deep)]">{data.length}</span></h2></div>
    <ul className="divide-y divide-[#deded0]">
      {data.map((p) => (
        <li key={p.linkId}>
          <article className="py-6">
            <p className="detail-kicker">
              {shortDate(p.date)} 일지 중 한 항목
              {p.slackPermalink && (
                <a href={p.slackPermalink} target="_blank" rel="noreferrer" className="ml-1.5 underline">Slack 원문</a>
              )}
            </p>
            <p className="mt-2 text-[18px] font-semibold leading-snug">&ldquo;{p.text}&rdquo;</p>
            <p className="text-[13px] text-ink-soft mt-2">
              {p.candidates.length > 1
                ? `${p.candidates.map((c) => `${c.title} ${percent(c.confidence)}`).join(" · ")} 로 비슷해서 여쭤봐요`
                : `확신이 낮아서 여쭤봐요 (${percent(p.candidates[0]?.confidence ?? 0)})`}
            </p>
            <div className="mt-4 flex flex-wrap gap-2">
              {p.candidates.map((c) => (
                <button
                  key={c.goalId}
                  type="button"
                  className="candy candy-mint"
                  disabled={resolve.isPending}
                  onClick={() => resolve.mutate({ linkId: p.linkId, goalId: c.goalId })}
                >
                  {c.title} <span className="text-xs opacity-65">{percent(c.confidence)}</span>
                </button>
              ))}
              <button type="button" className="candy candy-white" disabled={resolve.isPending} onClick={() => resolve.mutate({ linkId: p.linkId, goalId: null })}>
                목표 밖 업무예요
              </button>
            </div>
          </article>
        </li>
      ))}
    </ul></div>
    <aside className="h-fit border-t border-[var(--color-leaf-line)] pt-4 lg:border-t-0 lg:border-l lg:pl-6"><p className="detail-kicker">HOW IT WORKS</p><h3 className="mt-2 font-semibold">한 번 고르면 더 똑똑해져요</h3><p className="mt-2 text-sm leading-6 text-ink-soft">고른 답은 다음에 비슷한 일지를 분류할 때 예시로 써요. 확정된 일지만 건물 작업일에 반영돼요.</p></aside>
    </section>
  );
}
