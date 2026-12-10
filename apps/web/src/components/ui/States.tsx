"use client";

import clsx from "clsx";
import type { ReactNode } from "react";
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

/** 사람이 읽을 오류 문장. 서버에 닿지 못한 경우(브라우저의 "Failed to fetch")는 영어 대신 우리말로 */
function errorMessage(error: unknown): ReactNode {
  if (error instanceof TypeError) return <>서버와 연결이 잠시 끊겼어요<br />잠시 후 다시 시도해 주세요</>;
  if (error instanceof Error && error.message) return error.message;
  return "잠시 후 다시 시도해 주세요";
}

/**
 * 불러오기 실패. 없는 항목(404)이면 공사장 화면을 보여 준다.
 * 화면 전체가 실패하면 시무룩한 링링이와 '다시 시도하기' 버튼 (onRetry가 없으면 새로고침).
 * inline이면 폼 아래에 짧은 문장만 (저장 실패처럼 쓰던 내용을 지키며 다시 누를 수 있게).
 */
export function ErrorBox({ error, onRetry, inline = false }: { error: unknown; onRetry?: () => void; inline?: boolean }) {
  if (inline) {
    return <p role="alert" className="text-[13.5px] leading-relaxed text-[#9a6a40]">{errorMessage(error)}</p>;
  }
  if (error instanceof ApiError && error.status === 404) {
    return <NotFoundScene message={<>{error.message}<br />마을로 돌아가서 다시 찾아볼까요?</>} />;
  }
  return (
    <div role="alert" className="flex w-full flex-col items-center px-5 py-14 text-center">
      <Agent pose="sad" size={130} alt="" />
      <p className="mt-5 font-[family-name:var(--font-display)] text-[22px] font-bold text-[#3b3226] sm:text-[24px]">앗, 불러오지 못했어요</p>
      <p className="mt-2 text-[15px] leading-relaxed text-ink-soft break-keep">{errorMessage(error)}</p>
      <button type="button" className="candy candy-wood mt-6" onClick={() => (onRetry ? onRetry() : window.location.reload())}>다시 시도하기</button>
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
