"use client";

import Link from "next/link";
import { Card } from "@/components/ui/Card";
import { Pill } from "@/components/ui/Pill";
import { Empty, ErrorBox, Loading } from "@/components/ui/States";
import { TopBar } from "@/components/ui/TopBar";
import { useCompanySummary, useMe, useVillage } from "@/lib/hooks/queries";

export default function CompanyPage() {
  const { data, isPending, error } = useCompanySummary();
  const village = useVillage();
  const admin = useMe().data?.role === "admin";
  if (isPending) return <Loading />;
  if (error || !data) return <ErrorBox error={error} />;

  return (
    <main>
      <TopBar
        title="회사 목표 현황"
        sub={<>{village.data?.quarter.label} · 상위 목표마다 숫자만 모아 보여요. 개인 일지는 보이지 않아요</>}
        right={admin && <Link href="/admin/goals" className="candy candy-white" style={{ minHeight: 40, padding: "0 16px", fontSize: 14 }}>상위 목표 관리</Link>}
      />
      {data.length === 0 && (
        <Empty>{admin ? "이번 분기 상위 목표를 먼저 정해 주세요" : "관리자가 아직 이번 분기 상위 목표를 정하지 않았어요"}</Empty>
      )}
      <ul className="px-5 lg:px-0 flex flex-col gap-3 lg:grid lg:grid-cols-2 lg:gap-4">
        {data.map((s) => {
          const pct = s.goalCount ? Math.round((s.completedCount / s.goalCount) * 100) : 0;
          return (
            <li key={s.companyGoal.id}>
              <Card>
                <div className="flex flex-wrap gap-1.5">
                  {s.companyGoal.source === "lemonbase" && <Pill tone="lemon">레몬베이스</Pill>}
                  <Pill tone="sky">{s.companyGoal.kpi ? `KPI · ${s.companyGoal.kpi}` : "정성 목표"}</Pill>
                </div>
                <h2 className="font-[family-name:var(--font-display)] text-[20px] mt-1.5 leading-snug">{s.companyGoal.title}</h2>
                <dl className="mt-3 grid grid-cols-3 text-center">
                  <div><dt className="text-[12px] text-ink-soft">개인 목표</dt><dd className="font-[family-name:var(--font-display)] text-[22px]">{s.goalCount}개</dd></div>
                  <div><dt className="text-[12px] text-ink-soft">완공</dt><dd className="font-[family-name:var(--font-display)] text-[22px]">{s.completedCount}개</dd></div>
                  <div><dt className="text-[12px] text-ink-soft">작업일 합계</dt><dd className="font-[family-name:var(--font-display)] text-[22px]">{s.workDaysTotal}일</dd></div>
                </dl>
                <div className="mt-3 h-3.5 rounded-full bg-cream border-2 border-line overflow-hidden" role="img" aria-label={`완공 ${s.completedCount} / ${s.goalCount}`}>
                  <div className="h-full rounded-full bg-mint" style={{ width: `${pct}%` }} />
                </div>
                <p className="text-[12px] text-ink-soft mt-1">완공 {s.completedCount} / {s.goalCount}</p>
              </Card>
            </li>
          );
        })}
      </ul>
    </main>
  );
}
