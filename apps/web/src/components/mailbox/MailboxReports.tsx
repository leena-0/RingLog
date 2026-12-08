"use client";

import { useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api";
import type { MailboxReport } from "@/lib/api/types";
import { shortDate } from "@/lib/format";
import { keys, useMailboxReports } from "@/lib/hooks/queries";
import { Card } from "../ui/Card";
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
    <Card>
      <h2 className="font-[family-name:var(--font-display)] text-[18px]">받은 리포트</h2>
      <ul className="mt-2 flex flex-col gap-3">
        {data.map((r) => (
          <li key={r.id} className="border-t-2 border-line pt-3 first:border-0 first:pt-0">
            <div className="flex flex-wrap items-center gap-1.5">
              <Pill tone="sky">{KIND[r.kind]}</Pill>
              {!r.readAt && <Pill tone="pink">새 리포트</Pill>}
              {r.pendingLinkCount > 0 && <Pill tone="lemon">확인 필요 {r.pendingLinkCount}건 반영 전</Pill>}
            </div>
            <p className="mt-1 text-[15px]">{r.title}</p>
            <p className="text-[13px] text-ink-soft">{shortDate(r.periodStart)} ~ {shortDate(r.periodEnd)}</p>
            <PdfButton
              url={api.mailboxReportPdfUrl(r.id)}
              filename={`ringtopia-report-${r.id}.pdf`}
              className="candy candy-white w-full mt-2"
              onDone={() => qc.invalidateQueries({ queryKey: keys.mailboxReports })}
            >
              PDF 받기
            </PdfButton>
          </li>
        ))}
      </ul>
    </Card>
  );
}
