"use client";

import Link from "next/link";
import { useState } from "react";
import { AllGoalsOverview, type GoalScope } from "@/components/goal/AllGoalsOverview";
import { TopBar } from "@/components/ui/TopBar";
import { useMe } from "@/lib/hooks/queries";

const TABS: { id: GoalScope; label: string }[] = [
  { id: "mine", label: "내 목표" },
  { id: "team", label: "내 팀 목표" },
  { id: "all", label: "전체 목표" },
];

export default function GoalsPage() {
  const [tab, setTab] = useState<GoalScope>("mine");
  const admin = useMe().data?.role === "admin";
  return (
    <main>
      <TopBar
        title="목표"
        icon="goals"
        kicker="GOALS"
        sub="회사 전체 목표를 한눈에 보고, 내 목표를 눌러 진행 상황을 자세히 확인해요."
        right={<>
          {admin && <Link href="/admin/goals" className="candy candy-white">상위 목표 관리</Link>}
          <Link href="/goals/new" className="candy candy-mint">+ 새 목표</Link>
        </>}
      />
      <div className="mx-5 mb-5 lg:mx-0"><div className="ring-tabs" role="tablist" aria-label="목표 보기">
        {TABS.map((t) => (
          <button
            key={t.id}
            type="button"
            role="tab"
            id={`goals-tab-${t.id}`}
            aria-selected={tab === t.id}
            aria-controls="goals-panel"
            className="ring-tab"
            onClick={() => setTab(t.id)}
          >
            {t.label}
          </button>
        ))}
      </div></div>
      <div id="goals-panel" role="tabpanel" aria-labelledby={`goals-tab-${tab}`}>
        <AllGoalsOverview key={tab} scope={tab} />
      </div>
    </main>
  );
}
