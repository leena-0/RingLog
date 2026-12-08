"use client";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { api } from "@/lib/api";
import { useMe } from "@/lib/hooks/queries";
import { TopBar } from "@/components/ui/TopBar";
import { CompanyCard } from "@/components/customize/CompanyCard";
import { API_MODE } from "@/lib/api";
export default function AccountPage() {
 const {data: me} = useMe();
 const departments = useQuery({queryKey: ["departments"], queryFn: api.departments});
 const qc = useQueryClient(); const router = useRouter();
 return <main><TopBar title="내 계정" back="/" sub="회사와 부서 정보를 확인하세요" />
 <dl className="mx-auto max-w-lg rounded-3xl bg-white/80 p-6 space-y-5">{[["이름", me?.name], ["이메일", me?.email], ["회사", me?.company?.name], ["부서", departments.data?.find(d => d.id === me?.departmentId)?.name], ["직무", me?.jobTitle]].map(([label,value]) => <div key={label}><dt className="text-sm text-ink-soft">{label}</dt><dd className="mt-1 font-semibold">{value || "미등록"}</dd></div>)}</dl>
 {me?.role === "admin" && <Link href="/admin/goals" className="candy candy-white mt-6 w-full max-w-lg mx-auto">상위 목표 관리 (관리자)</Link>}
 {API_MODE === "live" && me?.role === "admin" && <CompanyCard />}
 <button className="candy candy-white mt-6" onClick={async () => { await api.logout(); qc.clear(); router.replace("/login"); }}>로그아웃</button></main>;
}
