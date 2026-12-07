"use client";

import Link from "next/link";
import { useState, type FormEvent } from "react";
import { AuthShell, Field, FormError, fieldClass, messageOf } from "@/components/auth/AuthShell";
import { api } from "@/lib/api";

export default function ForgotPasswordPage() {
  const [email, setEmail] = useState("");
  const [sent, setSent] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await api.forgotPassword(email);
      setSent(true);
    } catch (err) {
      setError(messageOf(err));
    } finally {
      setBusy(false);
    }
  };

  if (sent) {
    return (
      <AuthShell title="메일을 확인해 주세요" subtitle="가입된 이메일이면 비밀번호 재설정 링크를 보냈어요. 링크는 1시간 동안 쓸 수 있어요.">
        <Link href="/login" className="candy candy-white w-full">로그인 화면으로</Link>
      </AuthShell>
    );
  }

  return (
    <AuthShell title="비밀번호 재설정" subtitle="가입한 이메일로 새 비밀번호를 정하는 링크를 보내 드려요.">
      <form onSubmit={submit} className="flex flex-col gap-3">
        <Field label="이메일">
          <input type="email" autoComplete="email" required value={email} onChange={(e) => setEmail(e.target.value)} className={fieldClass} />
        </Field>
        <FormError message={error} />
        <button type="submit" disabled={busy} className="candy w-full">{busy ? "보내는 중" : "재설정 메일 받기"}</button>
      </form>
      <Link href="/login" className="text-center text-[14px] underline text-ink-soft">로그인 화면으로</Link>
    </AuthShell>
  );
}
