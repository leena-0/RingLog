"use client";

import Link from "next/link";
import type { ReactNode } from "react";

export type PageIcon = "goals" | "help" | "friends" | "mailbox" | "company";

const ICONS: Record<PageIcon, ReactNode> = {
  goals: <><circle cx="12" cy="12" r="8" /><circle cx="12" cy="12" r="4" /><circle cx="12" cy="12" r="0.8" fill="currentColor" /></>,
  help: <><path d="M9 18h6M10 21h4" /><path d="M12 3a6 6 0 0 0-3.6 10.8c.5.4.8 1 .8 1.7V16h5.6v-.5c0-.7.3-1.3.8-1.7A6 6 0 0 0 12 3z" /></>,
  friends: <><path d="M3 20v-7l5-4 5 4v7z" /><path d="M13 20v-5l4-3 4 3v5" /><path d="M7 20v-3h2v3" /></>,
  mailbox: <><rect x="3" y="6" width="18" height="13" rx="4" /><path d="M3 9l9 5 9-5" /></>,
  company: <path d="M5 20V11M12 20V5M19 20v-6" />,
};

/**
 * 페이지 제목.
 * - icon이 있으면 주요 탭용 '나이테 배너': 아이콘 타일·라벨·제목·버튼을 한 카드에 묶는다.
 * - 없으면(상세 화면) 가벼운 제목 줄. 버튼은 제목과 같은 줄에 둔다.
 */
export function TopBar({ title, back, right, sub, icon, kicker }: {
  title: string; back?: string; right?: ReactNode; sub?: ReactNode; icon?: PageIcon; kicker?: string;
}) {
  if (icon) {
    return (
      <header className="ring-hero mx-5 mb-6 lg:mx-0">
        <div className="relative flex flex-wrap items-center justify-between gap-x-6 gap-y-4">
          <div className="flex min-w-0 items-center gap-4">
            <span className="ring-hero-icon" aria-hidden="true">
              <svg viewBox="0 0 24 24" className="size-7" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round">{ICONS[icon]}</svg>
            </span>
            <div className="min-w-0">
              {kicker && <p className="ring-hero-kicker">{kicker}</p>}
              <h1 className="detail-title font-[family-name:var(--font-display)] text-[26px] font-bold leading-tight tracking-tight lg:text-[32px]">{title}</h1>
              {sub && <div className="mt-1 text-[14px] leading-relaxed text-[#7a6a58]">{sub}</div>}
            </div>
          </div>
          {right && <div className="flex shrink-0 flex-wrap items-center gap-2">{right}</div>}
        </div>
      </header>
    );
  }

  return (
    // 뒤로 가기는 제목 옆에 둔다. 위에 따로 두면 제목이 목표 탭(나이테 배너)보다 한참 아래에서 시작한다
    <header className="detail-header px-5 lg:px-0 pb-4 lg:pb-5 mb-2">
      <div className="flex flex-wrap items-end justify-between gap-x-4 gap-y-3">
        <div className="flex min-w-0 items-start gap-3">
          {back && (
            <Link href={back} aria-label="뒤로" className="candy candy-white candy-icon mt-0.5 shrink-0 lg:mt-1.5">
              <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M15 5l-7 7 7 7" /></svg>
            </Link>
          )}
          <div className="min-w-0">
            <h1 className="detail-title font-[family-name:var(--font-display)] text-[29px] lg:text-[38px] font-bold leading-tight tracking-tight">
              <RingMark />
              {title}
            </h1>
            {sub && <div className="text-[14px] text-ink-soft mt-2 leading-relaxed">{sub}</div>}
          </div>
        </div>
        {right && <div className="flex shrink-0 items-center gap-2 pb-1">{right}</div>}
      </div>
    </header>
  );
}

/** Ringtopia 나이테 마크 */
function RingMark() {
  return (
    <svg aria-hidden="true" viewBox="0 0 32 32" className="mr-2.5 inline-block size-[0.8em] -translate-y-[0.06em] align-middle">
      <circle cx="16" cy="16" r="15" fill="#f3e3c4" />
      <circle cx="16" cy="16" r="11.5" fill="none" stroke="#c99a63" strokeWidth="1.6" />
      <circle cx="16.5" cy="15.5" r="7.5" fill="none" stroke="#b5855a" strokeWidth="1.6" />
      <circle cx="16" cy="16" r="3.6" fill="none" stroke="#9c7150" strokeWidth="1.6" />
      <circle cx="16" cy="16" r="1.2" fill="#8a5f42" />
    </svg>
  );
}
