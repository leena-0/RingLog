"use client";

import { useEffect, useState } from "react";
import { ApiError } from "@/lib/api/client";
import { Agent } from "./Agent";
import { NotFoundScene } from "./NotFoundScene";

/**
 * 페이지 안 로딩은 이만큼 지나도 안 끝날 때만 캐릭터를 보여 준다.
 * 탭 이동처럼 금방 끝나는 로딩은 아무것도 띄우지 않아서 화면이 깜빡이지 않는다.
 * (전체 화면 로딩은 처음부터 보여 준다. 빈 화면이면 '멈췄나?' 싶으니까)
 */
export const LOADING_DELAY_MS = 1000;

/** 불러오는 중. fullscreen이면 화면 전체를 서비스 베이지 배경으로 덮고 처음부터 캐릭터를 보여 준다 (앱에 처음 들어올 때) */
export function Loading({ label = "불러오는 중", fullscreen = false }: { label?: string; fullscreen?: boolean }) {
  const [slow, setSlow] = useState(fullscreen);
  useEffect(() => {
    if (fullscreen) return;
    const t = window.setTimeout(() => setSlow(true), LOADING_DELAY_MS);
    return () => window.clearTimeout(t);
  }, [fullscreen]);

  const body = (
    <div role="status" aria-busy="true" className="grid place-items-center gap-3 py-16 text-ink-soft">
      {slow ? (
        <div className="agent-appear grid place-items-center gap-3">
          <Agent pose="arms" size={fullscreen ? 120 : 88} className="agent-hop" />
          <span className="font-[family-name:var(--font-display)]">{label}…</span>
        </div>
      ) : (
        <span className="sr-only">{label}</span>
      )}
    </div>
  );
  return fullscreen ? <div className="detail-shell grid min-h-dvh place-items-center">{body}</div> : body;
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
