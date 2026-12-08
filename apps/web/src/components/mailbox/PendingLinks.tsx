"use client";

import { Card } from "../ui/Card";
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
    <ul className="flex flex-col gap-3">
      {data.map((p) => (
        <li key={p.linkId}>
          <Card className="border-lemon">
            <p className="text-[13px] text-ink-soft">
              {shortDate(p.date)} 일지 중 한 항목
              {p.slackPermalink && (
                <a href={p.slackPermalink} target="_blank" rel="noreferrer" className="ml-1.5 underline">Slack 원문</a>
              )}
            </p>
            <p className="font-[family-name:var(--font-display)] text-[18px] mt-0.5 leading-snug">&ldquo;{p.text}&rdquo;</p>
            <p className="text-[13px] text-ink-soft mt-1">
              {p.candidates.length > 1
                ? `${p.candidates.map((c) => `${c.title} ${percent(c.confidence)}`).join(" · ")} 로 비슷해서 여쭤봐요`
                : `확신이 낮아서 여쭤봐요 (${percent(p.candidates[0]?.confidence ?? 0)})`}
            </p>
            <div className="mt-3 flex flex-col gap-2">
              {p.candidates.map((c) => (
                <button
                  key={c.goalId}
                  type="button"
                  className="candy candy-mint w-full"
                  disabled={resolve.isPending}
                  onClick={() => resolve.mutate({ linkId: p.linkId, goalId: c.goalId })}
                >
                  {c.title}
                </button>
              ))}
              <button type="button" className="candy candy-white w-full" disabled={resolve.isPending} onClick={() => resolve.mutate({ linkId: p.linkId, goalId: null })}>
                목표 밖 업무예요
              </button>
            </div>
            <p className="text-[12px] text-ink-soft mt-2">고른 답은 다음에 비슷한 일지를 분류할 때 예시로 써요.</p>
          </Card>
        </li>
      ))}
    </ul>
  );
}
