"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState, type FormEvent } from "react";
import { DepartmentManager } from "@/components/admin/DepartmentManager";
import { FormError, messageOf } from "@/components/auth/AuthShell";
import { Card } from "@/components/ui/Card";
import { Pill } from "@/components/ui/Pill";
import { Empty, ErrorBox, Loading } from "@/components/ui/States";
import { TopBar } from "@/components/ui/TopBar";
import type { AdminCompanyGoal, CompanyGoalInput } from "@/lib/api/types";
import { useAdminCompanyGoals, useCompanyGoalActions, useMe } from "@/lib/hooks/queries";

const field = "w-full rounded-2xl border-2 border-line bg-paper px-4 py-3 text-[16px] outline-none focus:border-pink";

/**
 * 상위 목표 관리 (관리자). 이번 분기 상위 목표를 정하면 사원이 하나를 골라 자기 목표(하위 목표)를 만든다.
 * 관리자는 상위 목표마다 걸린 목표 수만 보고, 누가 무엇을 만들었는지는 보지 않는다.
 */
export default function AdminGoalsPage() {
  const me = useMe();
  const router = useRouter();
  const admin = me.data?.role === "admin";
  // 관리자가 아니면 주소로 직접 들어와도 화면을 보여 주지 않고 목표 탭으로 돌려보낸다
  useEffect(() => {
    if (me.data && !admin) router.replace("/goals");
  }, [me.data, admin, router]);
  if (!admin) return <Loading />;
  return <AdminGoals />;
}

function AdminGoals() {
  const goals = useAdminCompanyGoals();
  if (goals.isPending) return <Loading />;
  if (goals.error) return <ErrorBox error={goals.error} />;

  return (
    <main>
      <TopBar
        title="상위 목표 관리"
        back="/goals"
        sub="사원들은 이 중 하나를 골라 자기 목표를 직접 만들어요"
      />
      <div className="px-5 lg:px-0 lg:max-w-2xl flex flex-col gap-4">
        <NewGoal />
        {goals.data.length === 0 ? (
          <Empty>아직 이번 분기 상위 목표가 없어요. 위에서 첫 상위 목표를 추가해 주세요</Empty>
        ) : (
          <ul className="flex flex-col gap-3">
            {goals.data.map((g) => (
              <li key={g.id}>
                <GoalRow goal={g} />
              </li>
            ))}
          </ul>
        )}
        <Card className="mt-4">
          <h2 className="font-[family-name:var(--font-display)] text-[18px]">부서</h2>
          <p className="mb-3 text-[13px] text-ink-soft">동료들이 가입할 때 고르는 부서예요</p>
          <DepartmentManager />
        </Card>
      </div>
    </main>
  );
}

function GoalFields({ value, onChange }: { value: CompanyGoalInput; onChange: (v: CompanyGoalInput) => void }) {
  return (
    <>
      <label className="flex flex-col gap-1.5">
        <span className="text-[14px]">상위 목표 이름</span>
        <input
          className={field}
          value={value.title}
          onChange={(e) => onChange({ ...value, title: e.target.value })}
          placeholder="예: 신규 입사자 경험 개선"
          maxLength={200}
          required
        />
      </label>
      <label className="flex flex-col gap-1.5">
        <span className="text-[14px]">KPI · 측정 기준 <span className="text-ink-soft">(선택)</span></span>
        <input
          className={field}
          value={value.kpi ?? ""}
          onChange={(e) => onChange({ ...value, kpi: e.target.value })}
          placeholder="예: 입사 30일 이탈률. 비우면 정성 목표"
          maxLength={500}
        />
      </label>
    </>
  );
}

const clean = (v: CompanyGoalInput): CompanyGoalInput => ({ title: v.title.trim(), kpi: v.kpi?.trim() || null });

function NewGoal() {
  const { create } = useCompanyGoalActions();
  const [value, setValue] = useState<CompanyGoalInput>({ title: "", kpi: null });

  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (value.title.trim().length < 2) return;
    create.mutate(clean(value), { onSuccess: () => setValue({ title: "", kpi: null }) });
  };

  return (
    <Card>
      <form onSubmit={submit} className="flex flex-col gap-3">
        <h2 className="font-[family-name:var(--font-display)] text-[18px]">상위 목표 추가</h2>
        <GoalFields value={value} onChange={setValue} />
        <FormError message={create.error ? messageOf(create.error) : null} />
        <button type="submit" className="candy w-full" disabled={value.title.trim().length < 2 || create.isPending}>
          {create.isPending ? "추가하는 중" : "추가하기"}
        </button>
      </form>
    </Card>
  );
}

function GoalRow({ goal }: { goal: AdminCompanyGoal }) {
  const { update, remove } = useCompanyGoalActions();
  const [editing, setEditing] = useState(false);
  const [value, setValue] = useState<CompanyGoalInput>({ title: goal.title, kpi: goal.kpi });
  const [error, setError] = useState<string | null>(null);

  const save = (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    update.mutate(
      { id: goal.id, input: clean(value) },
      { onSuccess: () => setEditing(false), onError: (err) => setError(messageOf(err)) },
    );
  };

  const del = () => {
    if (!window.confirm(`'${goal.title}' 상위 목표를 지울까요?`)) return;
    setError(null);
    remove.mutate(goal.id, { onError: (err) => setError(messageOf(err)) });
  };

  if (editing) {
    return (
      <Card>
        <form onSubmit={save} className="flex flex-col gap-3">
          <GoalFields value={value} onChange={setValue} />
          <FormError message={error} />
          <div className="flex gap-2">
            <button
              type="button"
              className="candy candy-white flex-1"
              onClick={() => {
                setEditing(false);
                setValue({ title: goal.title, kpi: goal.kpi });
                setError(null);
              }}
            >
              취소
            </button>
            <button type="submit" className="candy flex-1" disabled={value.title.trim().length < 2 || update.isPending}>
              {update.isPending ? "저장하는 중" : "저장"}
            </button>
          </div>
        </form>
      </Card>
    );
  }

  return (
    <Card>
      <div className="flex flex-wrap gap-1.5">
        {goal.source === "lemonbase" && <Pill tone="lemon">레몬베이스</Pill>}
        <Pill tone="sky">{goal.kpi ? `KPI · ${goal.kpi}` : "정성 목표"}</Pill>
      </div>
      <h3 className="font-[family-name:var(--font-display)] text-[19px] mt-1.5 leading-snug">{goal.title}</h3>
      <p className="text-[13px] text-ink-soft mt-1">이 상위 목표를 고른 목표 {goal.goalCount}개</p>
      <FormError message={error} />
      <div className="mt-3 flex gap-2">
        <button type="button" className="candy candy-white flex-1" onClick={() => setEditing(true)}>
          고치기
        </button>
        <button
          type="button"
          className="candy candy-white flex-1"
          onClick={del}
          disabled={goal.goalCount > 0 || remove.isPending}
          title={goal.goalCount > 0 ? "이 상위 목표를 고른 목표가 있어 지울 수 없어요" : undefined}
        >
          지우기
        </button>
      </div>
    </Card>
  );
}
