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
      <form onSubmit={submit} className="flex flex-col gap-5">
        <div className="flex items-center gap-3 rounded-2xl bg-[#f4ecdc] px-4 py-3">
          <span aria-hidden="true" className="grid size-9 shrink-0 place-items-center rounded-xl bg-[#fffdf8] text-[18px] shadow-[0_1px_2px_rgb(92_64_36_/_.12)]">🏡</span>
          <div className="min-w-0">
            <p className="text-[12px] font-semibold text-[#8a7a64]">회사 · Slack 워크스페이스</p>
            <p className="truncate text-[16px] font-bold text-[#3b3226]">{me.company?.name ?? "정해지지 않음"}</p>
          </div>
        </div>
        <Field label="소속 부서" need="required">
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
          <div className="rounded-2xl border-[1.5px] border-dashed border-[#d9c9ab] bg-[#fffaf0] p-4">
            <p className="mb-3 text-[13px] leading-relaxed text-[#73654f]">
              {departments.data?.length === 0
                ? "관리자예요. 아직 부서가 없으니 부서부터 추가해 주세요. 추가한 부서는 동료들도 가입할 때 골라요."
                : "관리자는 여기서 부서를 더 추가할 수 있어요."}
            </p>
            <DepartmentManager compact />
          </div>
        ) : (
          departments.data?.length === 0 && <p className="cozy-hint">아직 등록된 부서가 없어요. 관리자에게 부서 등록을 부탁해 주세요.</p>
        )}
        <Field label="직무" need="optional" hint="예: 인사 운영, 백엔드 개발">
          <input maxLength={100} value={jobTitle} onChange={(e) => setJobTitle(e.target.value)} placeholder="하는 일을 짧게 적어 주세요" className={fieldClass} />
        </Field>

        <div className="rounded-2xl border border-[var(--color-leaf-line)] bg-[var(--color-leaf-soft)] p-4 text-[14px] leading-relaxed">
          <p className="cozy-label !text-[15px]">업무일지 AI 분석 동의<small>필수</small></p>
          <ul className="mt-2 space-y-1.5 text-[13.5px] text-[#5f6655]">
            {["Slack 업무일지 채널에 쓴 내 일지를 AI가 읽고, 항목을 나눠 내 목표와 연결해요.",
              "주간 리포트와 평가 근거 리포트를 만들어 내 우체통으로 보내요.",
              "일지 원문과 리포트는 관리자를 포함해 다른 사람이 볼 수 없어요.",
              "공동 목표의 작업일 수와, 이름을 가린 해결 경험은 동료에게 보일 수 있어요."].map((t) => (
              <li key={t} className="flex gap-2"><span aria-hidden="true" className="mt-[7px] size-1.5 shrink-0 rounded-full bg-[var(--color-leaf-deep)]" />{t}</li>
            ))}
          </ul>
          <label className="mt-3 flex cursor-pointer items-center gap-2.5 rounded-xl bg-[#fffdf8] px-3 py-2.5 font-semibold text-[#3b3226]">
            <input type="checkbox" checked={consent} onChange={(e) => setConsent(e.target.checked)} className="cozy-check" />
            <span>위 내용에 동의해요</span>
          </label>
        </div>

        <FormError message={error} />
        <button type="submit" disabled={busy} className="candy candy-wood w-full">{busy ? "저장하는 중" : "다음: 마을 꾸미기 →"}</button>
      </form>
      <button type="button" onClick={logout} className="self-center text-[13px] text-[#8a7a64] underline underline-offset-4 hover:text-[#5d4a38]">다른 계정으로 로그인</button>
    </AuthShell>
  );
}
