"use client";

import Link from "next/link";
import type { ReactNode } from "react";

export function TopBar({ title, back, right, sub }: { title: string; back?: string; right?: ReactNode; sub?: ReactNode }) {
  return (
    <header className="pt-safe lg:pt-2 px-5 lg:px-0 pb-2 lg:pb-4">
      {(back || right) && (
      <div className="flex items-center justify-between gap-3 min-h-11">
        {back ? (
          <Link href={back} aria-label="뒤로" className="-ml-2 grid size-11 place-items-center rounded-full bg-paper/70 shadow-[var(--shadow-soft)]">
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M15 5l-7 7 7 7" /></svg>
          </Link>
        ) : (
          <span />
        )}
        {right}
      </div>
      )}
      <h1 className="font-[family-name:var(--font-display)] text-[28px] lg:text-[34px] leading-tight mt-2">{title}</h1>
      {sub && <div className="text-[14px] text-ink-soft mt-0.5">{sub}</div>}
    </header>
  );
}
