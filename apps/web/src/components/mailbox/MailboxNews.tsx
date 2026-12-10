"use client";

import clsx from "clsx";
import Link from "next/link";
import { api } from "@/lib/api";
import type { MailboxNews as News } from "@/lib/api/types";
import { shortDate } from "@/lib/format";
import { useMailboxNews, useNewsActions } from "@/lib/hooks/queries";
import { Empty, ErrorBox, Loading } from "../ui/States";
import { PdfButton } from "./PdfButton";

/** 알림이 도착한 때. 오늘이면 시각, 아니면 날짜 */
function when(createdAt: string) {
  const day = createdAt.slice(0, 10);
  const today = new Date().toISOString().slice(0, 10);
  return day === today ? createdAt.slice(11, 16) : shortDate(day);
}

function NewsIcon({ kind }: { kind: News["kind"] }) {
  return (
    <span className={clsx("news-icon", kind === "flower" && "is-flower")} aria-hidden="true">
      {kind === "flower" ? (
        <svg viewBox="0 0 24 24" className="size-[18px]" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
          <circle cx="12" cy="8.5" r="2" />
          <path d="M12 6.5c-.5-2.2 1.5-3.4 2.7-2.2 1.1 1.1.4 3-1.4 3.8M14 9c2.2.2 2.9 2.4 1.4 3.2-1.3.8-2.9-.2-3.3-1.8M10 9c-2.2.2-2.9 2.4-1.4 3.2 1.3.8 2.9-.2 3.3-1.8M12 6.5c.5-2.2-1.5-3.4-2.7-2.2-1.1 1.1-.4 3 1.4 3.8" />
          <path d="M12 10.5V20M12 17c-1.6-1.4-3.2-1.4-4.2-.9" />
        </svg>
      ) : (
        <svg viewBox="0 0 24 24" className="size-[18px]" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
          <rect x="3.5" y="6" width="17" height="12.5" rx="2.5" />
          <path d="M3.5 8.5l8.5 5 8.5-5" />
        </svg>
      )}
    </span>
  );
}

/**
 * 우체통 '소식': 정기 작업이 넣어 둔 리포트(주간·분기·반기)와 내 정원에 핀 꽃 알림.
 * 리포트는 PDF를 처음 받으면, 꽃은 정원에서 보면 읽음이 된다.
 */
export function MailboxNews() {
  const { data, isPending, error } = useMailboxNews();
  const { readFlower, readAll, refresh } = useNewsActions();

  if (isPending) return <Loading label="소식을 불러오는 중" />;
  if (error) return <ErrorBox error={error} />;
  if (!data.length) return <Empty>아직 도착한 소식이 없어요. 매주 월요일에 지난주 리포트가 와요.</Empty>;

  const unread = data.filter((n) => !n.read).length;

  return (
    <section aria-label="소식">
      <div className="mb-2 flex items-center justify-between gap-3 px-1">
        <p className="text-[13px] text-ink-soft">
          {unread > 0 ? <>읽지 않은 소식 <b className="text-ink">{unread}</b></> : "모든 소식을 읽었어요"}
        </p>
        {unread > 0 && (
          <button type="button" className="news-action" disabled={readAll.isPending} onClick={() => readAll.mutate()}>
            모두 읽음
          </button>
        )}
      </div>
      <ul className="news-box">
        {data.map((n) => (
          <li key={n.key} className={clsx("news-row", !n.read && "is-unread")}>
            <NewsIcon kind={n.kind} />
            <div className="min-w-0 flex-1">
              <p className="news-title">
                {!n.read && <span className="news-dot" aria-label="안 읽음" />}
                {n.title}
              </p>
              <p className="news-body">
                {n.body}
                {n.kind !== "weekly" && n.periodStart && n.periodEnd && <> · {shortDate(n.periodStart)} ~ {shortDate(n.periodEnd)}</>}
              </p>
            </div>
            <div className="flex shrink-0 flex-col items-end gap-1">
              <time className="text-[12px] text-ink-soft" dateTime={n.createdAt}>{when(n.createdAt)}</time>
              {n.reportId !== null && (
                <div className="text-right">
                  <PdfButton url={api.mailboxReportPdfUrl(n.reportId)} filename={`ringtopia-report-${n.reportId}.pdf`} className="news-action" onDone={refresh}>
                    PDF 받기
                  </PdfButton>
                </div>
              )}
              {n.flowerId !== null && (
                <Link href="/" className="news-action" onClick={() => !n.read && readFlower.mutate(n.flowerId!)}>
                  정원에서 보기
                </Link>
              )}
            </div>
          </li>
        ))}
      </ul>
      <p className="mt-3 px-1 text-[12px] text-ink-soft">
        리포트는 업무일지 기록을 모은 참고 자료예요. 셀프리뷰를 대신하지 않으니, 평가 시즌에 이 자료를 보며 직접 써 주세요.
      </p>
    </section>
  );
}
