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
  extra,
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
  /** 저장 버튼 옆에 둘 것 (수정 화면의 목표 삭제 등) */
  extra?: React.ReactNode;
  onSubmit: (input: CreateGoalInput) => void;
}) {
  const [companyGoalId, setCompanyGoalId] = useState<number | null>(initial?.companyGoalId ?? null);
  const [title, setTitle] = useState(initial?.title ?? "");
  const [criteria, setCriteria] = useState(initial?.doneCriteria ?? "");
  const [members, setMembers] = useState<number[]>(initial?.memberIds ?? []);

  // 상위 목표를 고르고, 이름과 완료 기준을 채우면 된다 (최소 글자 수는 없고 최대만 둔다)
  const ready = companyGoalId !== null && title.trim() !== "" && criteria.trim() !== "";
  const submit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!ready || companyGoalId === null) return;
    onSubmit({ companyGoalId, title, doneCriteria: criteria, memberIds: members });
  };

  return (
    <form onSubmit={submit} className="space-y-4 px-5 lg:px-0">
      <fieldset className="cozy-card p-5 sm:p-6">
        <StepTitle n={1} title="상위 목표 고르기" />
        <p className="cozy-hint mb-3 mt-1">관리자가 정한 이번 분기 상위 목표예요. 내 목표가 기여할 것을 하나 골라요</p>
        <div className="grid gap-2.5">
          {companies.map((c) => {
            const on = companyGoalId === c.id;
            return (
              <label
                key={c.id}
                className={clsx(
                  "flex cursor-pointer items-start gap-3 rounded-2xl border-[1.5px] px-4 py-3.5 transition-[background,border-color,box-shadow]",
                  on ? "border-[var(--color-leaf-deep)] bg-[var(--color-leaf-soft)] shadow-[0_0_0_3px_rgb(122_160_92_/_.15)]" : "border-[#e3d6c0] bg-[#fffdf9] hover:border-[#d3c1a2] hover:bg-[#fbf6ec]",
                )}
              >
                <input type="radio" name="company" className="sr-only" checked={on} onChange={() => setCompanyGoalId(c.id)} />
                <span aria-hidden="true" className={clsx("mt-0.5 grid size-5 shrink-0 place-items-center rounded-full border-[1.5px]", on ? "border-[var(--color-leaf-deep)] bg-[var(--color-leaf-deep)]" : "border-[#cdb995] bg-white")}>
                  {on && <span className="size-2 rounded-full bg-white" />}
                </span>
                <span className="min-w-0 flex-1">
                  <span className="block text-[15.5px] font-bold text-[#3b3226]">{c.title}</span>
                  <span className="mt-1.5 flex flex-wrap gap-1.5">
                    {c.source === "lemonbase" && <Pill tone="lemon">레몬베이스</Pill>}
                    <Pill tone="sky" wrap>{c.kpi ? `KPI · ${c.kpi}` : "정성 목표"}</Pill>
                  </span>
                </span>
              </label>
            );
          })}
        </div>
      </fieldset>

      <div className="cozy-card grid gap-5 p-5 sm:p-6">
        <label className="flex flex-col gap-2">
          <StepTitle n={2} title="내 목표 이름" note="하위 목표" />
          <input className="cozy-field" value={title} onChange={(e) => setTitle(e.target.value)} placeholder="예: 온보딩 가이드 리뉴얼" maxLength={TITLE_MAX} />
          <span className="flex items-baseline justify-between gap-3">
            <span className="cozy-hint">이 이름이 그대로 건물 이름이 돼요</span>
            <Count n={title.length} max={TITLE_MAX} />
          </span>
        </label>
        <label className="flex flex-col gap-2">
          <StepTitle n={3} title="완료 기준" />
          <textarea className="cozy-field min-h-28 resize-none leading-relaxed" value={criteria} onChange={(e) => setCriteria(e.target.value)} placeholder="예: 신규 입사자 온보딩 가이드 5장 전체 공개" maxLength={CRITERIA_MAX} />
          <span className="flex items-baseline justify-between gap-3">
            <span className="cozy-hint">AI가 일지를 이 목표에 연결할 때도 기준 문장으로 써요</span>
            <Count n={criteria.length} max={CRITERIA_MAX} />
          </span>
        </label>
      </div>

      <fieldset className="cozy-card p-5 sm:p-6">
        <StepTitle n={4} title="함께하는 동료" note="공동 목표일 때만" />
        {colleagues.length === 0 && <p className="cozy-hint mt-2">같은 회사 동료가 가입하면 여기서 함께할 동료를 고를 수 있어요</p>}
        <div className={clsx("flex flex-wrap gap-2", colleagues.length > 0 && "mt-3")}>
          {colleagues.map((u) => {
            const on = members.includes(u.id);
            return (
              <button
                key={u.id}
                type="button"
                aria-pressed={on}
                onClick={() => setMembers((m) => (on ? m.filter((x) => x !== u.id) : [...m, u.id]))}
                className={clsx("min-h-10 rounded-full border-[1.5px] px-4 text-[14px] font-semibold transition-colors", on ? "border-[var(--color-leaf-deep)] bg-[var(--color-leaf-soft)] text-[#3f5a36]" : "border-[#e3d6c0] bg-[#fffdf9] text-[#5d4a38] hover:bg-[#fbf6ec]")}
              >
                {on ? "✓ " : "+ "}{u.name}
              </button>
            );
          })}
        </div>
      </fieldset>

      {note && (
        <p className="flex gap-3 rounded-2xl border border-[#ecd9a8] bg-[#fbf1d9] px-4 py-3 text-[14px] leading-relaxed text-[#5d4a38]">
          <span aria-hidden="true">🌱</span><span>{note}</span>
        </p>
      )}

      <div className="flex flex-col items-stretch gap-3 pt-1 sm:flex-row sm:items-center sm:justify-end">
        {extra}
        <button type="submit" className="candy candy-wood sm:min-w-48" disabled={!ready || pending}>
          {pending ? pendingLabel : submitLabel}
        </button>
      </div>
      {Boolean(error) && <ErrorBox error={error} inline />}
    </form>
  );
}

/** 목표 이름은 건물 이름표로 쓰여서 짧게, 완료 기준은 문장 몇 개까지 */
const TITLE_MAX = 30;
const CRITERIA_MAX = 300;

/** 입력 칸 아래 오른쪽 글자 수 (예: 12/30) */
function Count({ n, max }: { n: number; max: number }) {
  return <span className="shrink-0 text-[12px] tabular-nums text-[#a3937a]" aria-hidden="true">{n}/{max}</span>;
}

/** 단계 번호(나이테 원)와 제목 */
function StepTitle({ n, title, note }: { n: number; title: string; note?: string }) {
  return (
    <span className="flex items-center gap-2.5 text-[17px] font-bold text-[#3b3226]">
      <span aria-hidden="true" className="grid size-7 shrink-0 place-items-center rounded-full border-2 border-[#c99a63] bg-[#f3e3c4] text-[12px] font-extrabold text-[#7a5636]">{n}</span>
      {title}
      {note && <span className="text-[13px] font-medium text-[#8a7a64]">({note})</span>}
    </span>
  );
}
