"use client";

import clsx from "clsx";
import { useState } from "react";
import type { CompanyGoal, CreateGoalInput, User } from "@/lib/api/types";
import { Pill } from "@/components/ui/Pill";
import { ErrorBox } from "@/components/ui/States";

/** 목표 등록·수정이 함께 쓰는 입력 칸. 값을 다 채우면 onSubmit으로 넘긴다 */
export function GoalForm({
  companies,
  colleagues,
  initial,
  submitLabel,
  pendingLabel,
  pending,
  error,
  note,
  onSubmit,
}: {
  companies: CompanyGoal[];
  colleagues: User[];
  initial?: CreateGoalInput;
  submitLabel: string;
  pendingLabel: string;
  pending: boolean;
  error: unknown;
  note?: React.ReactNode;
  onSubmit: (input: CreateGoalInput) => void;
}) {
  const [companyGoalId, setCompanyGoalId] = useState<number | null>(initial?.companyGoalId ?? null);
  const [title, setTitle] = useState(initial?.title ?? "");
  const [criteria, setCriteria] = useState(initial?.doneCriteria ?? "");
  const [members, setMembers] = useState<number[]>(initial?.memberIds ?? []);

  const ready = companyGoalId !== null && title.trim().length > 1 && criteria.trim().length > 3;
  const submit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!ready || companyGoalId === null) return;
    onSubmit({ companyGoalId, title, doneCriteria: criteria, memberIds: members });
  };

  const field = "w-full rounded-lg border border-[#cdd3c4] bg-[#fffdf8] px-4 py-3 text-[16px] outline-none focus:border-[var(--color-leaf-deep)]";

  return (
    <form onSubmit={submit} className="px-5 lg:px-0 max-w-3xl space-y-0">
      <fieldset className="border-b border-[#deded0] pb-7">
        <legend className="text-[17px] font-semibold"><span className="detail-kicker mr-3">01</span>상위 목표 고르기</legend>
        <p className="text-[13px] text-ink-soft mb-2">관리자가 정한 이번 분기 상위 목표예요. 내 목표가 기여할 것을 하나 골라요</p>
        <div className="divide-y divide-[#deded0] border-y border-[#deded0]">
          {companies.map((c) => (
            <label
              key={c.id}
              className={clsx(
                "flex cursor-pointer items-start gap-3 px-3 py-4 transition-colors",
                companyGoalId === c.id ? "bg-[var(--color-leaf-soft)]" : "hover:bg-[var(--color-leaf-soft)]",
              )}
            >
              <input type="radio" name="company" className="mt-1 size-5 accent-[var(--color-leaf-deep)]" checked={companyGoalId === c.id} onChange={() => setCompanyGoalId(c.id)} />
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

      <label className="flex flex-col gap-2 border-b border-[#deded0] py-7">
        <span className="text-[17px] font-semibold"><span className="detail-kicker mr-3">02</span>내 목표 이름 <span className="text-[14px] font-normal text-ink-soft">(하위 목표)</span></span>
        <input className={field} value={title} onChange={(e) => setTitle(e.target.value)} placeholder="예: 온보딩 가이드 리뉴얼" maxLength={40} />
        <span className="text-[13px] text-ink-soft">이 이름이 그대로 건물 이름이 돼요</span>
      </label>

      <label className="flex flex-col gap-2 border-b border-[#deded0] py-7">
        <span className="text-[17px] font-semibold"><span className="detail-kicker mr-3">03</span>완료 기준</span>
        <textarea className={clsx(field, "min-h-24 resize-none")} value={criteria} onChange={(e) => setCriteria(e.target.value)} placeholder="예: 신규 입사자 온보딩 가이드 5장 전체 공개" />
        <span className="text-[13px] text-ink-soft">AI가 일지를 이 목표에 연결할 때도 기준 문장으로 써요</span>
      </label>

      <fieldset className="border-b border-[#deded0] py-7">
        <legend className="text-[17px] font-semibold"><span className="detail-kicker mr-3">04</span>함께하는 동료 <span className="text-[14px] font-normal text-ink-soft">(공동 목표일 때만)</span></legend>
        <div className="mt-2 flex flex-wrap gap-2">
          {colleagues.map((u) => {
            const on = members.includes(u.id);
            return (
              <button
                key={u.id}
                type="button"
                aria-pressed={on}
                onClick={() => setMembers((m) => (on ? m.filter((x) => x !== u.id) : [...m, u.id]))}
                className={clsx("min-h-10 rounded-lg border px-4 text-[14px]", on ? "border-[var(--color-leaf-base)] bg-[var(--color-leaf-soft)]" : "border-[#d4d9ca] bg-[#fffdf8]")}
              >
                {on ? "✓ " : "+ "}{u.name}
              </button>
            );
          })}
        </div>
      </fieldset>

      {note && <p className="mt-6 border-l-2 border-[#dfbd68] bg-[#f8efd8] px-4 py-3 text-[14px]">{note}</p>}

      <button type="submit" className="candy candy-mint mt-6 w-full sm:w-auto" disabled={!ready || pending}>
        {pending ? pendingLabel : submitLabel}
      </button>
      {Boolean(error) && <ErrorBox error={error} />}
    </form>
  );
}
