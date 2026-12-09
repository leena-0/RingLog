import { SproutBadge } from "../village/Sprout";
import { Agent } from "./Agent";

/** 불러오는 중. fullscreen이면 화면 전체를 서비스 베이지 배경으로 덮는다 (로그인 확인 등 틀이 그려지기 전) */
export function Loading({ label = "불러오는 중", fullscreen = false }: { label?: string; fullscreen?: boolean }) {
  const body = (
    <div role="status" className="grid place-items-center gap-3 py-16 text-ink-soft">
      <Agent pose="arms" size={fullscreen ? 120 : 88} className="agent-hop" />
      <span className="font-[family-name:var(--font-display)]">{label}…</span>
    </div>
  );
  return fullscreen ? <div className="detail-shell grid min-h-dvh place-items-center">{body}</div> : body;
}

export function ErrorBox({ error }: { error: unknown }) {
  const msg = error instanceof Error ? error.message : "잠시 후 다시 시도해 주세요";
  return (
    <div role="alert" className="mx-5 my-8 rounded-[var(--radius-blob)] bg-pink-soft p-5 text-center">
      <SproutBadge size={56} sleepy />
      <p className="font-[family-name:var(--font-display)] text-lg mt-1">앗, 불러오지 못했어요</p>
      <p className="text-sm text-ink-soft mt-1 break-all">{msg}</p>
    </div>
  );
}

export function Empty({ children }: { children: React.ReactNode }) {
  return (
    <div className="grid place-items-center gap-1 py-8 text-center text-ink-soft">
      <SproutBadge size={52} sleepy />
      <div className="text-[14px]">{children}</div>
    </div>
  );
}
