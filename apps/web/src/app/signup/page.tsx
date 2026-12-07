"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState, type FormEvent } from "react";
import { AuthShell, Field, FormError, PASSWORD_MIN, fieldClass, messageOf } from "@/components/auth/AuthShell";
import { Loading } from "@/components/ui/States";
import { api, API_MODE } from "@/lib/api";
import type { Me } from "@/lib/api/types";
import { keys, useMe } from "@/lib/hooks/queries";

/**
 * 가입 화면.
 * - 로그인 전: 이메일 가입 폼 → 인증 메일 안내
 * - 로그인했지만 가입 정보가 없을 때(Slack·이메일 모두): 부서·직무·AI 분석 동의
 */
export default function SignupPage() {
  const router = useRouter();
  const me = useMe();

  useEffect(() => {
    if (me.data?.signedUp) router.replace(me.data.profile ? "/" : "/onboarding");
    else if (me.isSuccess && !me.data && API_MODE === "mock") router.replace("/login"); // 시연 모드는 시연 사용자로만
  }, [me.isSuccess, me.data, router]);

  if (me.isPending || me.data?.signedUp || (!me.data && API_MODE === "mock")) return <Loading label="준비하는 중" />;
  return me.data ? <SignupDetails me={me.data} /> : <EmailSignup />;
}

function EmailSignup() {
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [sentTo, setSentTo] = useState<string | null>(null);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (password !== confirm) return setError("비밀번호가 서로 달라요");
    setBusy(true);
    setError(null);
    try {
      await api.signup({ email, name, password });
      setSentTo(email.trim());
    } catch (err) {
      setError(messageOf(err));
    } finally {
      setBusy(false);
    }
  };

  if (sentTo) {
    return (
      <AuthShell title="메일을 확인해 주세요" subtitle={<><b>{sentTo}</b>로 인증 링크를 보냈어요.<br />24시간 안에 링크를 열면 가입이 끝나요.</>}>
        <p className="text-[14px] text-ink-soft text-center">메일이 안 보이면 스팸함을 확인하거나 잠시 뒤 다시 가입해 주세요.</p>
        <Link href="/login" className="candy candy-white w-full">로그인 화면으로</Link>
      </AuthShell>
    );
  }

  return (
    <AuthShell title="이메일로 가입하기" subtitle="Slack 계정이 있다면 Slack으로 시작하는 게 더 빨라요.">
      <form onSubmit={submit} className="flex flex-col gap-3">
        <Field label="이름">
          <input autoComplete="name" required maxLength={50} value={name} onChange={(e) => setName(e.target.value)} className={fieldClass} />
        </Field>
        <Field label="회사 이메일" hint="Slack 업무일지에 쓰는 계정과 같은 이메일이면 지난 일지가 이어져요.">
          <input type="email" autoComplete="email" required value={email} onChange={(e) => setEmail(e.target.value)} className={fieldClass} />
        </Field>
        <Field label="비밀번호" hint={`${PASSWORD_MIN}자 이상`}>
          <input type="password" autoComplete="new-password" required minLength={PASSWORD_MIN} maxLength={128} value={password} onChange={(e) => setPassword(e.target.value)} className={fieldClass} />
        </Field>
        <Field label="비밀번호 확인">
          <input type="password" autoComplete="new-password" required value={confirm} onChange={(e) => setConfirm(e.target.value)} className={fieldClass} />
        </Field>
        <FormError message={error} />
        <button type="submit" disabled={busy} className="candy w-full">{busy ? "보내는 중" : "인증 메일 받기"}</button>
      </form>
      <Link href="/login" className="text-center text-[14px] underline text-ink-soft">이미 계정이 있어요</Link>
    </AuthShell>
  );
}

function SignupDetails({ me }: { me: Me }) {
  const router = useRouter();
  const qc = useQueryClient();
  const departments = useQuery({ queryKey: ["departments"], queryFn: api.departments });
  const [departmentId, setDepartmentId] = useState<number | null>(me.departmentId);
  const [jobTitle, setJobTitle] = useState(me.jobTitle ?? "");
  const [consent, setConsent] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (departmentId === null) return setError("소속 부서를 골라 주세요");
    if (!consent) return setError("업무일지 AI 분석에 동의해야 RingLog를 쓸 수 있어요");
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
        {departments.data?.length === 0 && <p className="text-[13px] text-ink-soft">아직 등록된 부서가 없어요. 관리자에게 부서 등록을 부탁해 주세요.</p>}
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
