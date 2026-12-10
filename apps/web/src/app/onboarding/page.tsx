"use client";

import { useRouter } from "next/navigation";
import { useEffect } from "react";
import { ProfileEditor } from "@/components/customize/ProfileEditor";
import { SiteHeader } from "@/components/ui/SiteHeader";
import { Loading } from "@/components/ui/States";
import { TopBar } from "@/components/ui/TopBar";
import { useMe } from "@/lib/hooks/queries";

/**
 * 처음 로그인하면 여기서 캐릭터 → 나이테 땅 → 마을 이름을 고른다.
 * 마을 꾸미기 화면과 같은 틀(베이지 나이테 바탕, 위쪽 메뉴)을 쓴다.
 * 메뉴를 눌러도 마을을 다 만들기 전에는 (main) 화면이 다시 이리로 보낸다.
 */
export default function OnboardingPage() {
  const router = useRouter();
  const me = useMe();
  useEffect(() => {
    if (me.isSuccess && !me.data) router.replace("/login");
    else if (me.data && !me.data.signedUp) router.replace("/signup"); // 가입 정보부터
  }, [me.isSuccess, me.data, router]);
  if (!me.data || !me.data.signedUp) return <Loading label="준비하는 중" fullscreen />;

  return (
    <div className="detail-shell flex min-h-dvh flex-col">
      <SiteHeader me={me.data} />
      <main className="mx-auto w-full max-w-6xl flex-1 px-4 pt-3 pb-9 sm:px-6 sm:pt-5">
        <TopBar title="아바타와 마을 꾸미기" sub={<>{me.data.name}님의 마을을 만들어요. 캐릭터, 나이테 땅, 마을 이름을 골라 주세요</>} />
        <div className="px-5 lg:px-0"><ProfileEditor mode="onboarding" /></div>
      </main>
    </div>
  );
}
