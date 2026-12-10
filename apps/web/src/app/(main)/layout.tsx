"use client";

import { usePathname, useRouter } from "next/navigation";
import { useEffect, useRef, type ReactNode } from "react";
import { SiteFooter } from "@/components/ui/SiteFooter";
import { SiteHeader } from "@/components/ui/SiteHeader";
import { GuideTour } from "@/components/ui/GuideTour";
import { ErrorBox } from "@/components/ui/States";
import { SkyBackdrop } from "@/components/village/SkyBackdrop";
import { landOf, landSky } from "@/lib/customize";
import { useGuestbookNotifications, useMe } from "@/lib/hooks/queries";

/** 로그인한 사람만 들어오는 영역. */
export default function MainLayout({ children }: { children: ReactNode }) {
  const router = useRouter();
  const path = usePathname();
  const me = useMe();
  const guestbook = useGuestbookNotifications(Boolean(me.data?.signedUp && me.data?.profile));
  const scroller = useRef<HTMLDivElement>(null);
  const home = path === "/";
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

  // 들어올 때 로딩 화면은 띄우지 않는다. 로그인 안 했으면 곧장 로그인 화면, 했으면 곧장 내 마을. 확인하는 찰나는 빈 베이지 배경
  if (me.isPending) return <BlankScreen />;
  if (me.isError) return <main className="detail-shell grid min-h-dvh place-items-center"><ErrorBox error={me.error} onRetry={() => me.refetch()} /></main>;
  if (!me.data || !me.data.signedUp || !me.data.profile) return <BlankScreen />; // 로그인·가입·온보딩으로 보내는 중

  return (
    // 모든 페이지가 같은 틀: 헤더는 위에 고정, 스크롤은 헤더 아래 본문에서만. 그래서 로고·상단 탭이 페이지마다 같은 자리에 있다
    <div className={immersive ? "relative isolate flex h-dvh flex-col overflow-hidden" : "detail-shell flex h-dvh flex-col overflow-hidden"} style={home ? { background: landSky(landOf(me.data.profile.landId)) } : undefined}>
      {home && <SkyBackdrop theme={landOf(me.data.profile.landId)} />}
      <SiteHeader me={me.data} />
      {/* 처음 온 사람: 링링이가 탭을 옮겨 다니며 안내한다 */}
      <GuideTour userId={me.data.id} name={me.data.name} />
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
        <>
          <div ref={scroller} className="detail-scroll flex min-h-0 flex-1 flex-col overflow-y-auto">
            <div className="mx-auto flex w-full max-w-6xl flex-1 flex-col px-4 pt-3 pb-6 sm:px-6 sm:pt-5 sm:pb-9">{children}</div>
          </div>
          {/* 푸터는 스크롤 밖, 화면 맨 아래에 고정. 내 마을처럼 로고가 늘 네 모서리에 있다 */}
          <SiteFooter />
        </>
      )}
    </div>
  );
}

/** 로그인 확인·이동 중에 잠깐 보이는 빈 화면 (하늘 그라데이션 대신 서비스 베이지) */
function BlankScreen() {
  return <div className="detail-shell min-h-dvh" aria-busy="true" />;
}
