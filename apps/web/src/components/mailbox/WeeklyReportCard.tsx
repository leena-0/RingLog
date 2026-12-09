"use client";

import { api } from "@/lib/api";
import { shortDate } from "@/lib/format";
import { useVillage, useWeeklyReport } from "@/lib/hooks/queries";
import { Pill } from "../ui/Pill";
import { PdfButton } from "./PdfButton";
import { ErrorBox, Loading } from "../ui/States";

export function WeeklyReportCard() {
  const { data: r, isPending, error } = useWeeklyReport();
  const village = useVillage();
  if (isPending) return <Loading />;
  if (error || !r) return <ErrorBox error={error} />;

  return (
    <section>
      <div className="border-b border-[#d9d9ca] pb-4"><p className="detail-kicker">WEEKLY DIGEST</p><div className="mt-1 flex flex-wrap items-end justify-between gap-2"><h2 className="text-[22px] font-bold">지난주 리포트</h2><p className="text-[14px] text-ink-soft">{shortDate(r.weekStart)} ~ {shortDate(r.weekEnd)}</p></div><p className="mt-1 text-[13px] text-ink-soft">매주 월요일 도착 · Slack으로는 보내지 않아요</p></div>
      <div className="grid gap-9 lg:grid-cols-[minmax(0,1fr)_300px]">
      <div>

        <table className="mt-3 w-full text-[14px]">
          <caption className="sr-only">목표별 작업일</caption>
          <thead>
            <tr className="border-b border-[#d9d9ca] text-left text-[12px] text-ink-soft">
              <th className="py-1 font-normal">목표</th>
              <th className="py-1 font-normal text-right">이번 주</th>
              <th className="py-1 font-normal text-right">누적</th>
              <th className="py-1 font-normal text-right">층</th>
            </tr>
          </thead>
          <tbody>
            {r.rows.map((row) => (
              <tr key={row.goalId} className="border-b border-[#e3e3d8]">
                <td className="py-2 pr-2">{row.title}</td>
                <td className="py-2 text-right font-[family-name:var(--font-display)]">{row.weekDays}일</td>
                <td className="py-2 text-right">{row.totalDays}일</td>
                <td className="py-2 text-right">{row.floors}층</td>
              </tr>
            ))}
          </tbody>
        </table>
      <div className="detail-rule mt-6 pt-5">
        <h3 className="font-semibold">이번 주 연결된 주요 일지</h3>
        <ul className="mt-1.5 flex flex-col gap-1 text-[14px]">
          {r.highlights.length === 0 && <li className="text-ink-soft">없음</li>}
          {r.highlights.map((h) => (
            <li key={h.linkId}>{shortDate(h.date)} · {h.text}</li>
          ))}
        </ul>
        <h3 className="mt-5 font-semibold">기록이 없던 목표</h3>
        <p className="text-[14px]">{r.idleGoals.length ? r.idleGoals.join(", ") : "없음"}</p>
        {r.blockers && r.blockers.length > 0 && (
          <>
            <h3 className="mt-5 font-semibold">막힌 점과 해결</h3>
            <ul className="mt-1 flex flex-col gap-1.5 text-[14px]">
              {r.blockers.map((b, i) => (
                <li key={i} className="leading-snug">
                  <Pill tone={b.status === "resolved" ? "mint" : "pink"}>{b.status === "resolved" ? "해결" : "진행 중"}</Pill>{" "}
                  {shortDate(b.date)} · {b.problem}
                  {b.solution && <span className="block text-ink-soft pl-1">→ {b.solution}</span>}
                </li>
              ))}
            </ul>
          </>
        )}
        <h3 className="mt-5 font-semibold">목표 밖 업무</h3>
        <ul className="text-[14px]">
          {r.outOfGoal.length === 0 && <li className="text-ink-soft">없음</li>}
          {r.outOfGoal.map((o, i) => <li key={i}>{shortDate(o.date)} · {o.text}</li>)}
        </ul>
      </div>
      </div>
      <aside className="lg:border-l lg:border-[#d9d9ca] lg:pl-6">
        <p className="detail-kicker mt-5">AT A GLANCE</p>
        <div className="mt-3 grid grid-cols-3 gap-2 lg:grid-cols-1">
          <div className="border-t border-[#e0d9bd] py-2"><div className="text-[12px] text-ink-soft">확인 필요</div><div className="text-xl font-bold">{r.pendingCount}건</div></div>
          <div className="border-t border-[var(--color-leaf-line)] py-2"><div className="text-[12px] text-ink-soft">도움 주고받음</div><div className="text-xl font-bold">{r.helpGiven + r.helpReceived}회</div></div>
          <div className="border-t border-[#e0cbd2] py-2"><div className="text-[12px] text-ink-soft">받은 꽃</div><div className="text-xl font-bold">{r.flowersReceived}송이</div></div>
        </div>
      <div className="detail-rule mt-5 pt-5">
        <h3 className="font-semibold">분기 평가 근거 PDF</h3>
        <p className="text-[14px] text-ink-soft mt-1">
          분기 말에 목표별로 &lsquo;목표와 내 역할 · 수행한 일 · 결과 · 대표 일지 3건&rsquo;을 정리해 보내드려요. 일지에 없는 성과 수치는 만들지 않고 비워 둬요.
        </p>
        {village.data && (
          <PdfButton url={api.evidencePdfUrl(village.data.quarter.id)} filename={`ringtopia-${village.data.quarter.label}.pdf`}>
            {village.data.quarter.label} 근거 PDF 받기
          </PdfButton>
        )}
      </div>
      </aside>
      </div>
    </section>
  );
}
