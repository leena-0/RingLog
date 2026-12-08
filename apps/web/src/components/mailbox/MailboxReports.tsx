"use client";

import { useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api";
import type { MailboxReport } from "@/lib/api/types";
import { shortDate } from "@/lib/format";
import { keys, useMailboxReports } from "@/lib/hooks/queries";
import { Pill } from "../ui/Pill";
import { PdfButton } from "./PdfButton";

const KIND: Record<MailboxReport["kind"], string> = {
  weekly: "주간 리포트",
  quarter: "분기 평가 근거",
  half: "반기 평가 근거",
};

/** 정기 작업(매주 월요일, 분기·반기 종료 다음 날)이 우체통에 넣어 둔 리포트 PDF. 없으면 아무것도 안 보인다 */
export function MailboxReports() {
  const qc = useQueryClient();
  const { data } = useMailboxReports();
  if (!data?.length) return null;

  return (
    <section>
      <div className="border-b border-[#d9d9ca] pb-3"><p className="detail-kicker">DELIVERED</p><h2 className="detail-section-title mt-1">받은 리포트</h2></div>
      <p className="mt-3 text-[13px] text-ink-soft">
        업무일지 기록을 모은 참고 자료예요. 셀프리뷰를 대신하지 않으니, 평가 시즌에 이 자료를 보며 셀프리뷰를 직접 써 주세요.
      </p>
      <ul className="divide-y divide-[#deded0]">
        {data.map((r) => (
          <li key={r.id} className="grid gap-3 py-5 sm:grid-cols-[1fr_auto] sm:items-center">
            <div>
            <div className="flex flex-wrap items-center gap-1.5">
              <Pill tone="sky">{KIND[r.kind]}</Pill>
              {!r.readAt && <Pill tone="pink">새 리포트</Pill>}
              {r.pendingLinkCount > 0 && <Pill tone="lemon">확인 필요 {r.pendingLinkCount}건 반영 전</Pill>}
            </div>
            <p className="mt-2 text-[16px] font-semibold">{r.title}</p>
            <p className="text-[13px] text-ink-soft">{shortDate(r.periodStart)} ~ {shortDate(r.periodEnd)}</p>
            </div>
            <PdfButton
              url={api.mailboxReportPdfUrl(r.id)}
              filename={`ringtopia-report-${r.id}.pdf`}
              className="candy candy-white"
              onDone={() => qc.invalidateQueries({ queryKey: keys.mailboxReports })}
            >
              PDF 받기
            </PdfButton>
          </li>
        ))}
      </ul>
    </section>
  );
}
