"use client";

import Link from "next/link";
import Image from "next/image";
import { usePathname } from "next/navigation";
import type { User } from "@/lib/api/types";

const links = [
  { href: "/goals", label: "목표" },
  { href: "/help", label: "도움" },
  { href: "/mailbox", label: "우체통" },
  { href: "/company", label: "회사 목표" },
];

export function SiteHeader({ me, mailboxCount }: { me: User; mailboxCount?: number }) {
  const path = usePathname();

  return (
    <header className="relative z-10 bg-transparent px-4 py-2.5 sm:px-7">
      <div className="mx-auto flex max-w-7xl flex-wrap items-center gap-x-4 gap-y-2">
        <Link href="/" aria-label="RingLog 홈" className="flex shrink-0 items-center gap-1.5 text-xl font-bold tracking-tight sm:text-2xl">
          <Image src="/ringlog-logo.svg" alt="" width={36} height={36} className="size-9" />
          <span>RingLog</span>
        </Link>
        <nav aria-label="주요 메뉴" className="order-3 w-full sm:order-2 sm:w-auto sm:flex-1">
          <ul className="flex items-center justify-center gap-1 sm:gap-2">
            {links.map(({ href, label }) => (
              <li key={href}>
                <Link href={href} aria-current={path.startsWith(href) ? "page" : undefined} className="inline-flex min-h-9 items-center rounded-full px-3 text-[13px] font-semibold transition-colors hover:bg-white/25 aria-[current=page]:bg-white/35 sm:px-4 sm:text-[15px]">
                  {label}
                  {href === "/mailbox" && !!mailboxCount && <span className="ml-1.5 grid size-5 place-items-center rounded-full bg-pink-deep text-[11px] text-white">{mailboxCount}</span>}
                </Link>
              </li>
            ))}
          </ul>
        </nav>
        <Link href="/customize" aria-label={`${me.name} 계정 설정`} className="order-2 ml-auto flex min-h-9 items-center gap-2 rounded-full bg-white/25 px-3 text-[13px] font-semibold hover:bg-white/40 sm:order-3 sm:text-[15px]">
          <span className="grid size-6 place-items-center rounded-full bg-mint-soft text-mint-deep">{me.name.slice(0, 1)}</span>
          <span>{me.name}</span>
        </Link>
      </div>
    </header>
  );
}
