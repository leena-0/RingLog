"use client";

import { usePathname, useRouter } from "next/navigation";
import { useState } from "react";
import type { GuestbookNotifications } from "@/lib/api/types";
import { Agent } from "@/components/ui/Agent";

/**
 * 새 방명록 알림. 링링이가 포스트잇을 들고 화면 오른쪽 아래에 나타난다 (머리 영역 버튼을 가리지 않는다).
 * 누르면 방명록을 열고(읽음은 방명록 창이 처리), × 는 이번에 온 알림만 접는다. 새 글이 또 오면 다시 뜬다.
 */
export function GuestbookToast({ data }: { data: GuestbookNotifications | undefined }) {
  const router = useRouter();
  const path = usePathname();
  const [hidden, setHidden] = useState<string | null>(null);
  if (!data?.unreadCount) return null;
  const signature = `${data.unreadCount}:${data.latestAuthorName ?? ""}`;
  if (hidden === signature) return null;

  const open = () => (path === "/" ? window.dispatchEvent(new Event("open-guestbook")) : router.push("/?guestbook=1"));
  const others = data.unreadCount - 1;

  return (
    // 링링이가 방명록 포스트잇 한 장을 들고 와서 알려 준다. 포스트잇은 방명록 게시판 메모와 같은 종이·도토리 압정
    <div className="guestbook-toast" role="status">
      <div className="guestbook-toast-note">
        <span className="sticky-tape" aria-hidden="true" />
        <button type="button" className="guestbook-toast-main" onClick={open} aria-label={`새 방명록 ${data.unreadCount}장 보러 가기`}>
          <span className="block text-[12px] font-bold tracking-[.02em] text-[#a07a52]">새 방명록 {data.unreadCount > 9 ? "9+" : data.unreadCount}장이 왔어요!</span>
          <span className="mt-1 block text-[14.5px] font-bold leading-snug text-[#3b3226] break-keep">
            {data.latestAuthorName ? `${data.latestAuthorName}님` : "이웃"}{others > 0 ? ` 외 ${others}명` : ""}이 메모를 남겼어요
          </span>
          <span className="guestbook-toast-cta">보러 가기 →</span>
        </button>
        <button type="button" className="guestbook-toast-close" onClick={() => setHidden(signature)} aria-label="방명록 알림 닫기">
          <svg viewBox="0 0 24 24" className="size-3.5" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" aria-hidden="true"><path d="M7 7l10 10M17 7 7 17" /></svg>
        </button>
      </div>
      <Agent pose="arms" size={96} className="guestbook-toast-agent" />
    </div>
  );
}
