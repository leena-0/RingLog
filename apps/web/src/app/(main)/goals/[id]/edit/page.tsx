"use client";

import { useParams, useRouter } from "next/navigation";
import { useState } from "react";
import { DeleteGoalConfirm } from "@/components/goals/DeleteGoal";
import { GoalForm } from "@/components/goals/GoalForm";
import { Empty, ErrorBox, Loading } from "@/components/ui/States";
import { TopBar } from "@/components/ui/TopBar";
import { useColleagues, useCompanyGoals, useDeleteGoal, useGoal, useMe, useUpdateGoal } from "@/lib/hooks/queries";

export default function EditGoalPage() {
  const router = useRouter();
  const id = Number(useParams<{ id: string }>()?.id);
  const me = useMe();
  const goal = useGoal(id);
  const companies = useCompanyGoals();
  const colleagues = useColleagues();
  const update = useUpdateGoal(id);
  const remove = useDeleteGoal();
  const [deleting, setDeleting] = useState(false);

  if (goal.isPending || companies.isPending || me.isPending) return <Loading />;
  if (goal.error || !goal.data) return <ErrorBox error={goal.error} />;
  if (companies.error) return <ErrorBox error={companies.error} />;
  const g = goal.data;
  if (!g.editable) {
    return (
      <main className="mx-auto w-full max-w-2xl">
        <TopBar title="목표 수정" back={`/goals/${id}`} />
        <Empty>지난 분기 목표는 기록으로 남아서 고칠 수 없어요</Empty>
      </main>
    );
  }

  return (
    <main className="mx-auto w-full max-w-2xl">
      <TopBar title="목표 수정" back={`/goals/${id}`} sub={g.title} />
      <GoalForm
        companies={companies.data}
        colleagues={colleagues.data ?? []}
        initial={{
          companyGoalId: g.companyGoalId,
          title: g.title,
          doneCriteria: g.doneCriteria,
          memberIds: g.members.map((m) => m.userId).filter((uid) => uid !== me.data?.id),
        }}
        submitLabel="저장"
        pendingLabel="저장 중…"
        pending={update.isPending}
        error={update.error}
        note={<>이름을 바꾸면 건물 이름도 바뀌어요. 이미 연결된 일지는 그대로 남아요. 이 목표에 일지가 연결된 동료는 뺄 수 없어요.</>}
        extra={g.createdById === me.data?.id && (
          <button type="button" className="candy candy-danger sm:mr-auto" onClick={() => setDeleting(true)}>
            <svg aria-hidden="true" viewBox="0 0 24 24" className="size-4" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="M4 7h16M10 11v6M14 11v6M6 7l1 13h10l1-13M9 7V4h6v3" /></svg>
            목표 삭제
          </button>
        )}
        onSubmit={(input) => update.mutate(input, { onSuccess: () => router.replace(`/goals/${id}`) })}
      />
      {deleting && (
        <DeleteGoalConfirm
          shared={g.isShared}
          pending={remove.isPending}
          error={remove.error}
          onCancel={() => setDeleting(false)}
          onDelete={() => remove.mutate(g.id, { onSuccess: () => router.replace("/goals") })}
        />
      )}
    </main>
  );
}
