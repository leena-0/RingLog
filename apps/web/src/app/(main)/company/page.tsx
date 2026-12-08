"use client";

import Link from "next/link";
import { CompanyGoalsOverview } from "@/components/goal/CompanyGoalsOverview";
import { TopBar } from "@/components/ui/TopBar";
import { useMe, useVillage } from "@/lib/hooks/queries";

export default function CompanyPage() {
  const village = useVillage();
  const admin = useMe().data?.role === "admin";
  return <main><TopBar title="회사 목표" icon="company" kicker="COMPANY" sub={`${village.data?.quarter.label ?? ""} · 회사가 정한 상위 목표`} right={admin && <Link href="/admin/goals" className="candy candy-white">상위 목표 관리</Link>} /><CompanyGoalsOverview /></main>;
}
