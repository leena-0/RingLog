"use client";

import clsx from "clsx";
import { ApiError } from "@/lib/api/client";
import { Agent } from "./Agent";
import { NotFoundScene } from "./NotFoundScene";

/**
 * 페이지 안 로딩. 기능을 쓸 때마다 캐릭터가 깜빡이면 눈이 피곤해서 화면에는 아무것도 띄우지 않는다
 * (화면 읽기 도구에만 알린다). fullscreen이면 앱에 처음 들어올 때처럼 전체 로딩 화면을 보여 준다.
 */
export function Loading({ label = "불러오는 중", fullscreen = false }: { label?: string; fullscreen?: boolean }) {
  if (fullscreen) return <LoadingScreen label={label} />;
  return (
    <div role="status" aria-busy="true" className="py-16">
      <span className="sr-only">{label}</span>
    </div>
  );
}

/** 베이지 배경 + 통통 뛰는 AI 도우미. overlay면 지금 화면 위를 덮는다 (로고를 눌러 내 마을로 갈 때) */
export function LoadingScreen({ label, overlay = false }: { label: string; overlay?: boolean }) {
  return (
    <div role="status" aria-live="polite" className={clsx("detail-shell grid place-items-center", overlay ? "fixed inset-0 z-[100]" : "min-h-dvh")}>
      <div className="grid place-items-center gap-3 text-ink-soft">
        <Agent pose="arms" size={120} priority className="agent-hop" />
        <span className="font-[family-name:var(--font-display)]">{label}…</span>
      </div>
    </div>
  );
}

/** 불러오기 실패. 없는 항목(404)이면 공사장 화면을 보여 준다 */
export function ErrorBox({ error }: { error: unknown }) {
  if (error instanceof ApiError && error.status === 404) {
    return <NotFoundScene message={<>{error.message}<br />마을로 돌아가서 다시 찾아볼까요?</>} />;
  }
  const msg = error instanceof Error ? error.message : "잠시 후 다시 시도해 주세요";
  return (
    <div role="alert" className="mx-5 my-8 grid place-items-center gap-1 rounded-2xl border border-[#e3dccb] bg-[#fffdf8] p-6 text-center lg:mx-0">
      <Agent pose="arms" size={72} />
      <p className="mt-2 font-[family-name:var(--font-display)] text-lg">앗, 불러오지 못했어요</p>
      <p className="text-sm text-ink-soft break-all">{msg}</p>
    </div>
  );
}

export function Empty({ children }: { children: React.ReactNode }) {
  return (
    <div className="grid place-items-center gap-1 py-8 text-center text-ink-soft">
      <Agent pose="avatar" size={52} />
      <div className="text-[14px]">{children}</div>
    </div>
  );
}
