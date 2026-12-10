import type { ReactNode } from "react";
import { Agent } from "@/components/ui/Agent";

/** 로그인·가입 화면의 공통 틀: 가운데 링링이와 인사, 그 아래 종이 카드 */
export function AuthShell({ title, subtitle, children }: { title: string; subtitle?: ReactNode; children: ReactNode }) {
  return (
    <div className="detail-shell min-h-dvh">
    <main className="mx-auto flex min-h-dvh max-w-[520px] flex-col px-5 pt-safe pb-safe">
      <header className="mb-5 mt-10 text-center">
        <div className="mx-auto w-fit"><Agent pose="arms" size={88} /></div>
        <h1 className="mt-3 font-[family-name:var(--font-display)] text-[26px] font-extrabold leading-tight text-[#3b3226]">{title}</h1>
        {subtitle && <p className="mt-2 text-[15px] leading-relaxed text-[#73654f]">{subtitle}</p>}
      </header>
      <div className="cozy-card mb-10 flex flex-col gap-4 p-6 sm:p-7">{children}</div>
    </main>
    </div>
  );
}

export const fieldClass = "cozy-field";

/** 이름표·입력 칸·도움말 한 묶음. optional이면 이름표 옆에 '선택', required면 '필수' */
export function Field({ label, hint, need, children }: { label: string; hint?: string; need?: "required" | "optional"; children: ReactNode }) {
  return (
    <label className="flex flex-col gap-1.5">
      <span className="cozy-label">{label}{need && <small>{need === "required" ? "필수" : "선택"}</small>}</span>
      {children}
      {hint && <span className="cozy-hint">{hint}</span>}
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
