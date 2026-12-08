"use client";

import clsx from "clsx";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { Card } from "@/components/ui/Card";
import { Pill } from "@/components/ui/Pill";
import { Empty, ErrorBox, Loading } from "@/components/ui/States";
import { TopBar } from "@/components/ui/TopBar";
import { useColleagues, useCompanyGoals, useCreateGoal, useMe } from "@/lib/hooks/queries";

export default function NewGoalPage() {
  const router = useRouter();
  const companies = useCompanyGoals();
  const colleagues = useColleagues();
  const create = useCreateGoal();
  const admin = useMe().data?.role === "admin";
  const [companyGoalId, setCompanyGoalId] = useState<number | null>(null);
  const [title, setTitle] = useState("");
  const [criteria, setCriteria] = useState("");
  const [members, setMembers] = useState<number[]>([]);

  if (companies.isPending) return <Loading />;
  if (companies.error) return <ErrorBox error={companies.error} />;
  if (companies.data.length === 0) {
    return (
      <main>
        <TopBar title="새 목표 등록" back="/goals" />
        <Empty>
          {admin ? (
            <>
              이번 분기 상위 목표가 아직 없어요.
              <br />
              <Link href="/admin/goals" className="underline">상위 목표 정하러 가기</Link>
            </>
          ) : (
            <>관리자가 이번 분기 상위 목표를 정하면 목표를 등록할 수 있어요</>
          )}
        </Empty>
      </main>
    );
  }

  const ready = companyGoalId !== null && title.trim().length > 1 && criteria.trim().length > 3;

  const submit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!ready || companyGoalId === null) return;
    create.mutate(
      { companyGoalId, title, doneCriteria: criteria, memberIds: members },
      { onSuccess: () => router.replace("/") },
    );
  };

  const field = "w-full rounded-2xl border-2 border-line bg-paper px-4 py-3 text-[16px] outline-none focus:border-pink";

  return (
    <main>
      <TopBar title="새 목표 등록" back="/goals" sub="등록하면 마을에 부지가 생겨요" />
      <form onSubmit={submit} className="px-5 lg:px-0 lg:max-w-2xl flex flex-col gap-5">
        <fieldset>
          <legend className="font-[family-name:var(--font-display)] text-[17px]">1. 상위 목표 고르기</legend>
          <p className="text-[13px] text-ink-soft mb-2">관리자가 정한 이번 분기 상위 목표예요. 내 목표가 기여할 것을 하나 골라요</p>
          <div className="flex flex-col gap-2">
            {companies.data?.map((c) => (
              <label
                key={c.id}
                className={clsx(
                  "flex items-start gap-3 rounded-[22px] border-2 bg-paper p-3.5 cursor-pointer",
                  companyGoalId === c.id ? "border-pink bg-pink-soft" : "border-line",
                )}
              >
                <input type="radio" name="company" className="mt-1 size-5 accent-[#E0638B]" checked={companyGoalId === c.id} onChange={() => setCompanyGoalId(c.id)} />
                <span className="flex-1">
                  <span className="block text-[16px]">{c.title}</span>
                  <span className="mt-1 flex flex-wrap gap-1.5">
                    {c.source === "lemonbase" && <Pill tone="lemon">레몬베이스</Pill>}
                    <Pill tone="sky">{c.kpi ? `KPI · ${c.kpi}` : "정성 목표"}</Pill>
                  </span>
                </span>
              </label>
            ))}
          </div>
        </fieldset>

        <label className="flex flex-col gap-1.5">
          <span className="font-[family-name:var(--font-display)] text-[17px]">2. 내 목표 이름 <span className="text-[14px] text-ink-soft font-[family-name:var(--font-body)]">(하위 목표)</span></span>
          <input className={field} value={title} onChange={(e) => setTitle(e.target.value)} placeholder="예: 온보딩 가이드 리뉴얼" maxLength={40} />
          <span className="text-[13px] text-ink-soft">이 이름이 그대로 건물 이름이 돼요</span>
        </label>

        <label className="flex flex-col gap-1.5">
          <span className="font-[family-name:var(--font-display)] text-[17px]">3. 완료 기준</span>
          <textarea className={clsx(field, "min-h-24 resize-none")} value={criteria} onChange={(e) => setCriteria(e.target.value)} placeholder="예: 신규 입사자 온보딩 가이드 5장 전체 공개" />
          <span className="text-[13px] text-ink-soft">AI가 일지를 이 목표에 연결할 때도 기준 문장으로 써요</span>
        </label>

        <fieldset>
          <legend className="font-[family-name:var(--font-display)] text-[17px]">함께하는 동료 <span className="text-[14px] text-ink-soft font-[family-name:var(--font-body)]">(공동 목표일 때만)</span></legend>
          <div className="mt-2 flex flex-wrap gap-2">
            {colleagues.data?.map((u) => {
              const on = members.includes(u.id);
              return (
                <button
                  key={u.id}
                  type="button"
                  aria-pressed={on}
                  onClick={() => setMembers((m) => (on ? m.filter((x) => x !== u.id) : [...m, u.id]))}
                  className={clsx("min-h-11 rounded-full border-2 px-4 text-[15px]", on ? "border-mint-deep bg-mint-soft" : "border-line bg-paper")}
                >
                  {on ? "✓ " : "+ "}{u.name}
                </button>
              );
            })}
          </div>
        </fieldset>

        <Card className="bg-lemon-soft border-lemon text-[14px]">
          등록한 다음부터는 Slack 일지 채널에 평소처럼 쓰기만 하면 돼요. Ringtopia가 &lsquo;오늘 한 일&rsquo;을 이 목표에 연결해요.
        </Card>

        <button type="submit" className="candy w-full" disabled={!ready || create.isPending}>
          {create.isPending ? "부지 다지는 중…" : "부지 만들기"}
        </button>
        {create.error && <ErrorBox error={create.error} />}
      </form>
    </main>
  );
}
