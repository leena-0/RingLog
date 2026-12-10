"use client";

import Link from "next/link";
import Image from "next/image";
import { usePathname } from "next/navigation";
import type { User } from "@/lib/api/types";
import { PaintedFace } from "@/components/village/ArtSprite";

const links = [
  { href: "/goals", label: "목표" },
  { href: "/help", label: "해결 노트" },
  { href: "/friends", label: "이웃 마을" },
  { href: "/museum", label: "역사 박물관" },
];

export function SiteHeader({ me }: { me: User }) {
  const path = usePathname() ?? "";

  return (
    <header className="relative z-10 bg-transparent px-4 py-2.5 sm:px-7">
      <div className="flex w-full flex-wrap items-center gap-x-4 gap-y-2">
        <Link href="/" aria-label="Ringtopia 홈" className="flex shrink-0 items-center">
          <Image src="/ringtopia-logo-brown.webp" alt="Ringtopia" width={1520} height={507} className="h-7 w-auto sm:h-8" unoptimized />
        </Link>
        <nav aria-label="주요 메뉴" className="order-3 w-full sm:order-2 sm:w-auto sm:flex-1">
          <ul className="flex items-center justify-center gap-1 sm:gap-2">
            {links.map(({ href, label }) => (
              <li key={href}>
                <Link href={href} aria-current={path.startsWith(href) ? "page" : undefined} className="site-nav-link">
                  {label}
                </Link>
              </li>
            ))}
          </ul>
        </nav>
        <Link href="/account" aria-label={`${me.name} 계정 설정`} className="site-nav-account order-2 ml-auto sm:order-3">
          <PaintedFace person={me.profile?.personId} kind={me.profile?.characterId} outfitId={me.profile?.outfitId} size={28} />
          <span>{me.name}</span>
        </Link>
      </div>
    </header>
  );
}
