"use client";

import { usePathname, useRouter } from "next/navigation";
import { useEffect, useRef, useState, type ReactNode } from "react";
import { SiteFooter } from "@/components/ui/SiteFooter";
import { SiteHeader } from "@/components/ui/SiteHeader";
import { ErrorBox, Loading } from "@/components/ui/States";
import { LandBackdrop } from "@/components/village/LandBackdrop";
import { landOf, landSky } from "@/lib/customize";
import { useGuestbookNotifications, useMe } from "@/lib/hooks/queries";

/** 첫 진입 로딩 화면을 보여 주는 최소 시간 */
const MIN_LOADING_MS = 800;

/** 로그인한 사람만 들어오는 영역. */
export default function MainLayout({ children }: { children: ReactNode }) {
  const router = useRouter();
  const path = usePathname();
  const me = useMe();
  const guestbook = useGuestbookNotifications(Boolean(me.data?.signedUp && me.data?.profile));
  const scroller = useRef<HTMLDivElement>(null);
  const home = path === "/";
  // 처음 들어올 때 로딩 화면이 훅 지나가지 않게 최소한 잠깐은 보여 준다. 레이아웃은 탭을 옮겨도 그대로라 처음 한 번만 해당된다
  const [shown, setShown] = useState(false);
  useEffect(() => { const t = window.setTimeout(() => setShown(true), MIN_LOADING_MS); return () => window.clearTimeout(t); }, []);
  // 이웃 마을 방문도 내 마을처럼 화면 전체를 쓴다. 하늘은 주인의 땅이라 페이지가 직접 깐다
  const visiting = /^\/friends\/\d+$/.test(path ?? "");
  const immersive = home || visiting;

  // 창이 아니라 본문 영역이 스크롤되므로, 페이지를 옮기면 맨 위로 되돌린다
  useEffect(() => { scroller.current?.scrollTo(0, 0); }, [path]);

  useEffect(() => {
    if (me.isSuccess && !me.data) router.replace("/login");
    else if (me.data && !me.data.signedUp) router.replace("/signup"); // 부서·동의를 아직 안 했으면
    else if (me.data && !me.data.profile) router.replace("/onboarding"); // 캐릭터·땅을 아직 안 골랐으면
  }, [me.isSuccess, me.data, router]);

  if (me.isPending || !shown) return <Loading label="마을로 가는 중" fullscreen />;
  if (me.isError) return <ErrorBox error={me.error} />;
  if (!me.data || !me.data.signedUp || !me.data.profile) return <Loading label="마을로 가는 중" fullscreen />;

  return (
    // 모든 페이지가 같은 틀: 헤더는 위에 고정, 스크롤은 헤더 아래 본문에서만. 그래서 로고·상단 탭이 페이지마다 같은 자리에 있다
    <div className={immersive ? "relative isolate flex h-dvh flex-col overflow-hidden" : "detail-shell flex h-dvh flex-col overflow-hidden"} style={home ? { background: landSky(landOf(me.data.profile.landId)) } : undefined}>
      {home && <LandBackdrop land={landOf(me.data.profile.landId)} />}
      <SiteHeader me={me.data} />
      {Boolean(guestbook.data?.unreadCount) && <button type="button"
        className="fixed right-4 top-28 z-30 max-w-[min(90vw,320px)] rounded-2xl border-2 border-[#c39962] bg-[#fff5dc] px-4 py-3 text-left text-sm font-semibold text-[#725748] shadow-lg sm:top-20"
        onClick={() => path === "/" ? window.dispatchEvent(new Event("open-guestbook")) : router.push("/?guestbook=1")}
        aria-label={`새 방명록 ${guestbook.data?.unreadCount}개 확인하기`}>
        💌 {guestbook.data?.latestAuthorName}님이 방명록을 남겼어요
        <span className="ml-2 rounded-full bg-[#c85f5f] px-2 py-0.5 text-xs text-white">{guestbook.data?.unreadCount}</span>
      </button>}
      {immersive ? <>
        <div className="flex min-h-0 flex-1 flex-col">{children}</div>
        <SiteFooter />
      </> : (
        <div ref={scroller} className="detail-scroll flex min-h-0 flex-1 flex-col overflow-y-auto">
          <div className="mx-auto flex w-full max-w-6xl flex-1 flex-col px-4 pt-3 pb-6 sm:px-6 sm:pt-5 sm:pb-9">{children}</div>
          <SiteFooter />
        </div>
      )}
    </div>
  );
}
