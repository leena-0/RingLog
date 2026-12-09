import type { ReactNode } from "react";
import { Agent } from "@/components/ui/Agent";

/** 로그인·가입·비밀번호 화면의 공통 틀 */
export function AuthShell({ title, subtitle, children }: { title: string; subtitle?: ReactNode; children: ReactNode }) {
  return (
    <div className="detail-shell min-h-dvh">
    <main className="mx-auto max-w-md min-h-dvh px-6 pt-safe pb-safe flex flex-col">
      <header className="mt-10 mb-6 text-center">
        <div className="mx-auto w-fit"><Agent pose="arms" size={84} /></div>
        <h1 className="mt-2 font-[family-name:var(--font-display)] text-[28px] leading-tight">{title}</h1>
        {subtitle && <p className="mt-2 text-[15px] text-ink-soft leading-relaxed">{subtitle}</p>}
      </header>
      <div className="flex flex-col gap-3 mb-8">{children}</div>
    </main>
    </div>
  );
}

export const fieldClass =
  "min-h-12 w-full rounded-2xl border-2 border-line bg-white px-4 text-[16px] outline-none focus:border-[var(--color-leaf-deep)]";

export function Field({ label, hint, children }: { label: string; hint?: string; children: ReactNode }) {
  return (
    <label className="flex flex-col gap-1.5">
      <span className="text-[13px] text-ink-soft">{label}</span>
      {children}
      {hint && <span className="text-[12px] text-ink-soft">{hint}</span>}
    </label>
  );
}

export function FormError({ message }: { message: string | null }) {
  if (!message) return null;
  return (
    <p role="alert" className="text-[14px] text-pink-deep">
      {message}
    </p>
  );
}

/** 오류 객체에서 보여 줄 문장. 백엔드 ApiError는 이미 사용자용 문장이다. */
export function messageOf(e: unknown): string {
  return e instanceof Error && e.message ? e.message : "잠시 후 다시 시도해 주세요";
}
