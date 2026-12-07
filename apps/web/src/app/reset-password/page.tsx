"use client";

import { useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useState, type FormEvent } from "react";
import { AuthShell, Field, FormError, PASSWORD_MIN, fieldClass, messageOf } from "@/components/auth/AuthShell";
import { Loading } from "@/components/ui/States";
import { api } from "@/lib/api";
import { keys } from "@/lib/hooks/queries";

/** 재설정 메일의 링크(/reset-password?token=...)가 여는 화면 */
export default function ResetPasswordPage() {
  return (
    <Suspense fallback={<Loading label="준비하는 중" />}>
      <ResetPassword />
    </Suspense>
  );
}

function ResetPassword() {
  const router = useRouter();
  const qc = useQueryClient();
  const token = useSearchParams().get("token");
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  if (!token) {
    return (
      <AuthShell title="링크가 올바르지 않아요" subtitle="메일의 링크를 다시 열거나, 재설정 메일을 다시 받아 주세요.">
        <Link href="/forgot-password" className="candy w-full">재설정 메일 다시 받기</Link>
      </AuthShell>
    );
  }

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (password !== confirm) return setError("비밀번호가 서로 달라요");
    setBusy(true);
    setError(null);
    try {
      const me = await api.resetPassword(token, password);
      qc.clear();
      qc.setQueryData(keys.me, me);
      router.replace("/");
    } catch (err) {
      setError(messageOf(err));
      setBusy(false);
    }
  };

  return (
    <AuthShell title="새 비밀번호 정하기">
      <form onSubmit={submit} className="flex flex-col gap-3">
        <Field label="새 비밀번호" hint={`${PASSWORD_MIN}자 이상`}>
          <input type="password" autoComplete="new-password" required minLength={PASSWORD_MIN} maxLength={128} value={password} onChange={(e) => setPassword(e.target.value)} className={fieldClass} />
        </Field>
        <Field label="새 비밀번호 확인">
          <input type="password" autoComplete="new-password" required value={confirm} onChange={(e) => setConfirm(e.target.value)} className={fieldClass} />
        </Field>
        <FormError message={error} />
        <button type="submit" disabled={busy} className="candy w-full">{busy ? "저장하는 중" : "비밀번호 바꾸고 로그인"}</button>
      </form>
      <Link href="/forgot-password" className="text-center text-[14px] underline text-ink-soft">재설정 메일 다시 받기</Link>
    </AuthShell>
  );
}
