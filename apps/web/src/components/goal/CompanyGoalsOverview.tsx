"use client";

import { useMemo, useState } from "react";
import { Empty, ErrorBox, Loading } from "@/components/ui/States";
import { useCompanySummary } from "@/lib/hooks/queries";

/** 회사가 정한 상위 목표만 보여 준다. 전체 목표의 하위 목표 목록과 구분한다. */
export function CompanyGoalsOverview() {
  const { data, isPending, error } = useCompanySummary();
  const [query, setQuery] = useState("");
  const [status, setStatus] = useState("all");
  const filtered = useMemo(() => (data ?? []).filter((s) => {
    const matches = `${s.companyGoal.title} ${s.companyGoal.kpi ?? ""}`.toLocaleLowerCase().includes(query.trim().toLocaleLowerCase());
    return matches && (status === "all" || (status === "done" ? s.goalCount > 0 && s.goalCount === s.completedCount : s.goalCount === 0 || s.goalCount > s.completedCount));
  }), [data, query, status]);

  if (isPending) return <Loading />;
  if (error || !data) return <ErrorBox error={error} />;
  return (
    <section aria-label="회사 목표 현황" className="px-5 lg:px-0">
      <div className="mb-4 flex flex-wrap gap-2">
        <label className="sr-only" htmlFor="company-goal-search">목표 검색</label>
        <input id="company-goal-search" type="search" value={query} onChange={(e) => setQuery(e.target.value)} placeholder="목표 검색" className="min-h-10 w-full max-w-xs rounded-lg border border-[#d8d9ce] bg-[#fffdf9] px-3 text-sm outline-none focus:border-[var(--color-leaf-deep)]" />
        <label className="sr-only" htmlFor="company-goal-status">진행 상태</label>
        <select id="company-goal-status" value={status} onChange={(e) => setStatus(e.target.value)} className="min-h-10 rounded-lg border border-[#d8d9ce] bg-[#fffdf9] px-3 text-sm">
          <option value="all">전체 상태</option><option value="active">진행 중</option><option value="done">완료</option>
        </select>
      </div>
      <div className="overflow-x-auto">
        <table className="w-full min-w-[650px] text-left text-sm">
          <caption className="sr-only">회사 목표별 연결 목표와 진행 상태</caption>
          <thead className="border-y border-[#d9d9ca] bg-[#f0f0eb] text-xs text-ink-soft"><tr><th className="px-4 py-3 font-semibold">목표</th><th className="px-4 py-3 font-semibold">연결 목표</th><th className="px-4 py-3 font-semibold">완공</th><th className="px-4 py-3 font-semibold">작업일</th><th className="px-4 py-3 font-semibold">진행 상태</th></tr></thead>
          <tbody className="divide-y divide-[#e1e2d8]">
            {filtered.map((s) => {
              const pct = s.goalCount ? Math.round((s.completedCount / s.goalCount) * 100) : 0;
              return <tr key={s.companyGoal.id} className="hover:bg-[var(--color-leaf-soft)]">
                <th scope="row" className="px-4 py-4 font-semibold"><span className="mr-2 text-[var(--color-leaf-deep)]">◆</span>{s.companyGoal.title}{s.companyGoal.kpi && <span className="mt-1 block pl-6 text-xs font-normal text-ink-soft">KPI · {s.companyGoal.kpi}</span>}</th>
                <td className="px-4 py-4 tabular-nums">{s.goalCount}개</td><td className="px-4 py-4 tabular-nums">{s.completedCount}개</td><td className="px-4 py-4 tabular-nums">{s.workDaysTotal}일</td>
                <td className="px-4 py-4"><div className="flex items-center gap-2"><span className="min-w-12 text-xs">{s.goalCount === 0 ? "준비" : pct === 100 ? "완료" : "진행 중"}</span><span className="h-1.5 w-20 rounded-full bg-[#e0e4d8]"><span className="block h-full rounded-full bg-[var(--color-leaf-deep)]" style={{ width: `${pct}%` }} /></span><span className="text-xs tabular-nums text-ink-soft">{pct}%</span></div></td>
              </tr>;
            })}
          </tbody>
        </table>
      </div>
      {filtered.length === 0 && <Empty>{data.length ? "조건에 맞는 목표가 없어요." : "이번 분기 회사 목표가 없어요."}</Empty>}
    </section>
  );
}

