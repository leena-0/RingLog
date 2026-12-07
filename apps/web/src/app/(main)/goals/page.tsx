"use client";

import Link from "next/link";
import { useState } from "react";
import CompanyPage from "../company/page";
import { GoalCard } from "@/components/goal/GoalCard";
import { ErrorBox, Loading, Empty } from "@/components/ui/States";
import { TopBar } from "@/components/ui/TopBar";
import { useVillage } from "@/lib/hooks/queries";

export default function GoalsPage() {
  const [tab, setTab] = useState("mine");
  const { data: v, isPending, error } = useVillage();
  if (isPending) return <Loading />;
  if (error || !v) return <ErrorBox error={error} />;
  return (
    <div>
      <div className="mb-5 flex gap-2" aria-label="목표 보기">
        <button className="candy candy-white" aria-pressed={tab === "mine"} onClick={() => setTab("mine")}>내 목표</button>
        <button className="candy candy-white" aria-pressed={tab === "company"} onClick={() => setTab("company")}>회사 목표</button>
      </div>
      {tab === "company" ? <CompanyPage /> : <main>
      <TopBar title="내 목표" sub={`${v.quarter.label} · 목표 하나가 건물 하나예요`} />
      <div className="px-5 lg:px-0 flex flex-col gap-2.5 lg:grid lg:grid-cols-2 lg:gap-3">
        {v.goals.length === 0 && <Empty>아직 등록한 목표가 없어요</Empty>}
        {v.goals.map((g, i) => (
          <GoalCard key={g.id} goal={g} index={i} />
        ))}
        <Link href="/goals/new" className="candy mt-3 w-full lg:col-span-2 lg:w-fit lg:mt-2">+ 새 목표 등록</Link>
      </div>
    </main>}
    </div>
  );
}
