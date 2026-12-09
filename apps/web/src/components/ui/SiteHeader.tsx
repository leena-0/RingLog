"use client";

import Link from "next/link";
import Image from "next/image";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { createPortal } from "react-dom";
import { preloadAgent } from "@/components/ui/Agent";
import { LoadingScreen } from "@/components/ui/States";
import type { User } from "@/lib/api/types";
import { PaintedFace } from "@/components/village/ArtSprite";

/** 로고를 눌러 내 마을로 갈 때 '마을로 가는 중' 화면을 보여 주는 시간 */
const VILLAGE_LOADING_MS = 2500;

const links = [
  { href: "/goals", label: "목표" },
  { href: "/help", label: "해결 노트" },
  { href: "/friends", label: "이웃 마을" },
];

export function SiteHeader({ me }: { me: User }) {
  const path = usePathname();
  const [goingHome, setGoingHome] = useState(false);
  preloadAgent("arms"); // 로고를 누르자마자 캐릭터가 배경과 같이 뜨도록
  useEffect(() => {
    if (!goingHome) return;
    const t = window.setTimeout(() => setGoingHome(false), VILLAGE_LOADING_MS);
    return () => window.clearTimeout(t);
  }, [goingHome]);

  return (
    <header className="relative z-10 bg-transparent px-4 py-2.5 sm:px-7">
      <div className="mx-auto flex max-w-7xl flex-wrap items-center gap-x-4 gap-y-2">
        <Link href="/" aria-label="Ringtopia 홈" className="flex shrink-0 items-center" onClick={(e) => {
          if (e.metaKey || e.ctrlKey || e.shiftKey || e.altKey || e.button !== 0) return; // 새 탭으로 열 때는 그대로
          setGoingHome(true);
        }}>
          <Image src="/ringtopia-logo-brown.png" alt="Ringtopia" width={2172} height={724} className="h-7 w-auto sm:h-8" unoptimized />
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
      {goingHome && createPortal(<LoadingScreen label="마을로 가는 중" overlay />, document.body)}
    </header>
  );
}
