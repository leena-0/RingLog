"use client";

import { useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { Field, FormError, PASSWORD_MIN, fieldClass, messageOf } from "@/components/auth/AuthShell";
import { Card } from "@/components/ui/Card";
import { api } from "@/lib/api";
import type { Me } from "@/lib/api/types";
import { keys } from "@/lib/hooks/queries";

/**
 * 이메일 로그인 비밀번호 정하기·바꾸기. 가입은 Slack으로만 하고, 이메일은 Slack 계정 이메일이다.
 * 바꾸면 다른 기기의 로그인은 끊기고 지금 기기는 그대로 이어진다.
 */
export function PasswordCard({ me }: { me: Me }) {
  const qc = useQueryClient();
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [confirm, setConfirm] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState(false);
  const [busy, setBusy] = useState(false);

  if (!me.email) {
    return (
      <Card className="mt-8">
        <h2 className="font-[family-name:var(--font-display)] text-[18px]">이메일 로그인</h2>
        <p className="mt-1 text-[14px] text-ink-soft">Slack 계정에 이메일이 없어 이메일 로그인을 쓸 수 없어요. Slack으로 로그인해 주세요.</p>
      </Card>
    );
  }

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (next !== confirm) return setError("새 비밀번호가 서로 달라요");
    setBusy(true);
    setError(null);
    setDone(false);
    try {
      const saved = await api.setPassword(me.hasPassword ? current : null, next);
      qc.setQueryData(keys.me, saved);
      setCurrent("");
      setNext("");
      setConfirm("");
      setDone(true);
    } catch (err) {
      setError(messageOf(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Card className="mt-8">
      <h2 className="font-[family-name:var(--font-display)] text-[18px]">이메일 로그인</h2>
      <p className="mt-1 text-[14px] text-ink-soft">
        {me.hasPassword ? "비밀번호를 바꾸면 다른 기기의 로그인은 끊겨요." : "비밀번호를 정하면 Slack 없이도 이메일로 로그인할 수 있어요."}
      </p>
      <form onSubmit={submit} className="mt-3 flex flex-col gap-3">
        <Field label="아이디 (Slack 계정 이메일)">
          <input value={me.email} readOnly autoComplete="username" className={`${fieldClass} bg-paper text-ink-soft`} />
        </Field>
        {me.hasPassword && (
          <Field label="현재 비밀번호">
            <input type="password" autoComplete="current-password" required value={current} onChange={(e) => setCurrent(e.target.value)} className={fieldClass} />
          </Field>
        )}
        <Field label={me.hasPassword ? "새 비밀번호" : "비밀번호"} hint={`${PASSWORD_MIN}자 이상`}>
          <input type="password" autoComplete="new-password" required minLength={PASSWORD_MIN} maxLength={128} value={next} onChange={(e) => setNext(e.target.value)} className={fieldClass} />
        </Field>
        <Field label="비밀번호 확인">
          <input type="password" autoComplete="new-password" required value={confirm} onChange={(e) => setConfirm(e.target.value)} className={fieldClass} />
        </Field>
        <FormError message={error} />
        {done && <p className="text-[14px] text-mint-deep">저장했어요. 이제 이메일로도 로그인할 수 있어요.</p>}
        <button type="submit" disabled={busy} className="candy candy-white w-full">{busy ? "저장하는 중" : me.hasPassword ? "비밀번호 바꾸기" : "비밀번호 정하기"}</button>
      </form>
    </Card>
  );
}
