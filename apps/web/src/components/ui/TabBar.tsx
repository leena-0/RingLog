"use client";

import clsx from "clsx";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { NAV, isActive } from "./nav";



export function TabBar({ badge }: { badge?: number }) {
  const path = usePathname() ?? "";
  return (
    <nav aria-label="주요 메뉴" className="fixed bottom-0 inset-x-0 z-20 pb-safe lg:hidden">
      <div className="mx-auto max-w-md px-4">
        <ul className="flex justify-around rounded-[26px] bg-paper/95 backdrop-blur border-2 border-line shadow-[var(--shadow-soft)] px-2 py-1.5">
          {NAV.map((t) => {
            const active = isActive(t.href, path);
            return (
              <li key={t.href}>
                <Link
                  href={t.href}
                  aria-current={active ? "page" : undefined}
                  className={clsx(
                    "relative flex flex-col items-center gap-0.5 rounded-2xl px-3.5 py-1.5 min-w-16 text-[12px] font-[family-name:var(--font-display)] transition-colors",
                    active ? "bg-pink-soft text-ink" : "text-ink-soft",
                  )}
                >
                  <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                    {t.icon}
                  </svg>
                  {t.label}
                  {t.href === "/mailbox" && !!badge && (
                    <span className="absolute top-0.5 right-2.5 grid min-w-5 h-5 place-items-center rounded-full bg-ink px-1 text-[11px] text-white">{badge}</span>
                  )}
                </Link>
              </li>
            );
          })}
        </ul>
      </div>
    </nav>
  );
}
