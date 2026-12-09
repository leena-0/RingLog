import Link from "next/link";
import type { Goal } from "@/lib/api/types";
import { shortDate } from "@/lib/format";
import { Pill } from "../ui/Pill";
import { colorFor } from "../village/palette";

export function GoalCard({ goal, index }: { goal: Goal; index: number }) {
  void index;
  const c = colorFor(goal.id);
  const stageText =
    goal.stage === "completed" ? "완공" : goal.stage === "lot" ? "부지" : goal.floors === 0 ? "골조 공사 중" : `${goal.floors}층`;
  return (
    <Link
      href={`/goals/${goal.id}`}
      className="group flex items-center gap-4 border-b border-[#deded0] py-4 transition-colors hover:bg-[var(--color-leaf-soft)]"
    >
      <span aria-hidden="true" className="grid size-12 shrink-0 place-items-center rounded-lg font-semibold text-[14px]" style={{ background: c.wall }}>
        {goal.stage === "lot" ? "부지" : goal.stage === "completed" ? "완공" : `${goal.floors}F`}
      </span>
      <span className="min-w-0 flex-1">
        <span className="flex items-center gap-1.5">
          <span className="truncate text-[17px] font-semibold">{goal.title}</span>
          {goal.isShared && <Pill tone="lavender">공동 {goal.members.length}명</Pill>}
        </span>
        <span className="block text-[13px] text-ink-soft mt-0.5">
          {stageText} · 작업일 {goal.workDays}일{goal.lastWorkDate ? ` · 마지막 ${shortDate(goal.lastWorkDate)}` : ""}
        </span>
      </span>
      {goal.stage !== "completed" && goal.stage !== "lot" && (
        <Pill tone={goal.craneActive ? "lemon" : "gray"}>{goal.craneActive ? "크레인 가동" : "멈춤"}</Pill>
      )}
      <span className="text-lg text-[var(--color-leaf-deep)] transition-transform group-hover:translate-x-1" aria-hidden="true">↗</span>
    </Link>
  );
}
