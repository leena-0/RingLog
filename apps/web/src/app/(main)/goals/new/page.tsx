"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { GoalForm } from "@/components/goals/GoalForm";
import { Empty, ErrorBox, Loading } from "@/components/ui/States";
import { TopBar } from "@/components/ui/TopBar";
import { useColleagues, useCompanyGoals, useCreateGoal, useMe } from "@/lib/hooks/queries";

export default function NewGoalPage() {
  const router = useRouter();
  const companies = useCompanyGoals();
  const colleagues = useColleagues();
  const create = useCreateGoal();
  const admin = useMe().data?.role === "admin";

  if (companies.isPending) return <Loading />;
  if (companies.error) return <ErrorBox error={companies.error} />;
  if (companies.data.length === 0) {
    return (
      <main className="mx-auto w-full max-w-2xl">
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

  return (
    <main className="mx-auto w-full max-w-2xl">
      <TopBar title="새 목표 등록" back="/goals" sub="등록하면 마을에 부지가 생겨요" />
      <GoalForm
        companies={companies.data}
        colleagues={colleagues.data ?? []}
        submitLabel="부지 만들기"
        pendingLabel="부지 다지는 중…"
        pending={create.isPending}
        error={create.error}
        note={<>등록한 다음부터는 Slack 일지 채널에 평소처럼 쓰기만 하면 돼요. Ringtopia가 &lsquo;오늘 한 일&rsquo;을 이 목표에 연결해요.</>}
        onSubmit={(input) => create.mutate(input, { onSuccess: () => router.replace("/") })}
      />
    </main>
  );
}
