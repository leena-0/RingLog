"use client";

import { useQueryClient } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { useEffect, useState, type FormEvent } from "react";
import { DepartmentManager } from "@/components/admin/DepartmentManager";
import { AuthShell, Field, FormError, fieldClass, messageOf } from "@/components/auth/AuthShell";
import { Loading } from "@/components/ui/States";
import { api } from "@/lib/api";
import type { Me } from "@/lib/api/types";
import { keys, useDepartments, useMe } from "@/lib/hooks/queries";

/**
 * 가입 정보 화면. 가입은 Slack으로만 하고, Slack 로그인 직후 여기서 부서·직무·AI 분석 동의를 받는다.
 * 회사는 Slack 워크스페이스로 이미 정해져 있어서 보여 주기만 한다.
 */
export default function SignupPage() {
  const router = useRouter();
  const me = useMe();

  useEffect(() => {
    if (me.isSuccess && !me.data) router.replace("/login");
    else if (me.data?.signedUp) router.replace(me.data.profile ? "/" : "/onboarding");
  }, [me.isSuccess, me.data, router]);

  if (!me.data || me.data.signedUp) return <Loading label="준비하는 중" />;
  return <SignupDetails me={me.data} />;
}

function SignupDetails({ me }: { me: Me }) {
  const router = useRouter();
  const qc = useQueryClient();
  const departments = useDepartments();
  const [departmentId, setDepartmentId] = useState<number | null>(me.departmentId);
  const [jobTitle, setJobTitle] = useState(me.jobTitle ?? "");
  const [consent, setConsent] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (departmentId === null) return setError("소속 부서를 골라 주세요");
    if (!consent) return setError("업무일지 AI 분석에 동의해야 Ringtopia를 쓸 수 있어요");
    setBusy(true);
    setError(null);
    try {
      const saved = await api.saveSignup({ departmentId, jobTitle: jobTitle.trim() || null, consent });
      qc.setQueryData(keys.me, saved);
      router.replace(saved.profile ? "/" : "/onboarding");
    } catch (err) {
      setError(messageOf(err));
      setBusy(false);
    }
  };

  const logout = async () => {
    await api.logout();
    qc.clear();
    router.replace("/login");
  };

  return (
    <AuthShell
      title={`${me.name}님, 반가워요`}
      subtitle={
        me.journalCount > 0
          ? <>지난 업무일지 <b>{me.journalCount}건</b>을 찾았어요.<br />가입을 마치면 바로 마을에 이어져요.</>
          : "마을을 만들기 전에 몇 가지만 알려 주세요."
      }
    >
      <form onSubmit={submit} className="flex flex-col gap-4">
        <div className="rounded-2xl border-2 border-line bg-white px-4 py-3">
          <p className="text-[13px] text-ink-soft">회사 · Slack 워크스페이스</p>
          <p className="text-[16px]">{me.company?.name ?? "정해지지 않음"}</p>
        </div>
        <Field label="소속 부서 (필수)">
          <select
            required
            value={departmentId ?? ""}
            onChange={(e) => setDepartmentId(e.target.value ? Number(e.target.value) : null)}
            className={fieldClass}
          >
            <option value="">{departments.isPending ? "불러오는 중" : "부서를 골라 주세요"}</option>
            {departments.data?.map((d) => (
              <option key={d.id} value={d.id}>{d.name}</option>
            ))}
          </select>
        </Field>
        {me.role === "admin" ? (
          <div className="rounded-2xl border-2 border-dashed border-line p-3">
            <p className="mb-2 text-[13px] text-ink-soft">
              {departments.data?.length === 0
                ? "관리자예요. 아직 부서가 없으니 부서부터 추가해 주세요. 추가한 부서는 동료들도 가입할 때 골라요."
                : "관리자는 여기서 부서를 더 추가할 수 있어요."}
            </p>
            <DepartmentManager compact />
          </div>
        ) : (
          departments.data?.length === 0 && <p className="text-[13px] text-ink-soft">아직 등록된 부서가 없어요. 관리자에게 부서 등록을 부탁해 주세요.</p>
        )}
        <Field label="직무 (선택)" hint="예: 인사 운영, 백엔드 개발">
          <input maxLength={100} value={jobTitle} onChange={(e) => setJobTitle(e.target.value)} className={fieldClass} />
        </Field>

        <div className="rounded-2xl border-2 border-line bg-paper p-4 text-[14px] leading-relaxed">
          <p className="font-[family-name:var(--font-display)] text-[16px]">업무일지 AI 분석 동의 (필수)</p>
          <ul className="mt-2 list-disc pl-5 text-ink-soft space-y-1">
            <li>Slack 업무일지 채널에 쓴 내 일지를 AI가 읽고, 항목을 나눠 내 목표와 연결해요.</li>
            <li>주간 리포트와 평가 근거 리포트를 만들어 내 우체통으로 보내요.</li>
            <li>일지 원문과 리포트는 관리자를 포함해 다른 사람이 볼 수 없어요.</li>
            <li>공동 목표의 작업일 수와, 이름을 가린 해결 경험은 동료에게 보일 수 있어요.</li>
          </ul>
          <label className="mt-3 flex items-center gap-2">
            <input type="checkbox" checked={consent} onChange={(e) => setConsent(e.target.checked)} className="size-5 accent-[#E0638B]" />
            <span>위 내용에 동의해요</span>
          </label>
        </div>

        <FormError message={error} />
        <button type="submit" disabled={busy} className="candy w-full">{busy ? "저장하는 중" : "다음: 마을 꾸미기"}</button>
      </form>
      <button type="button" onClick={logout} className="text-center text-[14px] underline text-ink-soft">다른 계정으로 로그인</button>
    </AuthShell>
  );
}
