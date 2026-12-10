"use client";

import clsx from "clsx";
import Link from "next/link";
import Image from "next/image";
import { usePathname } from "next/navigation";
import type { User } from "@/lib/api/types";
import { CharacterBadge } from "../character/Character";
import { NAV, isActive } from "./nav";

/** PC(1024px 이상)에서 왼쪽에 고정되는 메뉴 */
export function Sidebar({ me, badge }: { me: User; badge?: number }) {
  const path = usePathname() ?? "";
  return (
    <aside className="hidden lg:flex fixed inset-y-0 left-0 z-20 w-64 flex-col gap-6 border-r-2 border-line bg-paper/80 backdrop-blur px-5 py-7">
      <Link href="/" aria-label="Ringtopia 홈" className="flex items-center px-2">
        <Image src="/ringtopia-logo-brown.webp" alt="Ringtopia" width={1520} height={507} className="h-8 w-auto" unoptimized />
      </Link>

      <nav aria-label="주요 메뉴">
        <ul className="flex flex-col gap-1.5">
          {NAV.map((t) => {
            const active = isActive(t.href, path);
            return (
              <li key={t.href}>
                <Link
                  href={t.href}
                  aria-current={active ? "page" : undefined}
                  className={clsx(
                    "flex items-center gap-3 rounded-2xl px-4 min-h-12 font-[family-name:var(--font-display)] text-[17px] transition-colors",
                    active ? "bg-pink-soft text-ink" : "text-ink-soft hover:bg-cream",
                  )}
                >
                  <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                    {t.icon}
                  </svg>
                  <span className="flex-1">{t.label}</span>
                  {t.href === "/mailbox" && !!badge && <span className="grid min-w-6 h-6 place-items-center rounded-full bg-ink px-1.5 text-[12px] text-white">{badge}</span>}
                </Link>
              </li>
            );
          })}
        </ul>
      </nav>

      <Link href="/customize" className="mt-auto flex items-center gap-3 rounded-[22px] bg-cream border-2 border-line p-3 hover:border-pink">
        <CharacterBadge kind={me.profile?.characterId} outfitId={me.profile?.outfitId} size={52} ring />
        <span className="min-w-0">
          <span className="block font-[family-name:var(--font-display)] text-[16px] truncate">{me.name}</span>
          <span className="block text-[13px] text-ink-soft truncate">{me.profile?.villageName} · 꾸미기</span>
        </span>
      </Link>
    </aside>
  );
}
