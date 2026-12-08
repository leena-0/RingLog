"use client";

import { useRouter } from "next/navigation";
import { useEffect } from "react";
import { ProfileEditor } from "@/components/customize/ProfileEditor";
import { Loading } from "@/components/ui/States";
import { useMe } from "@/lib/hooks/queries";

/** 처음 로그인하면 여기서 캐릭터 → 나이테 땅 → 마을 이름을 고른다 */
export default function OnboardingPage() {
  const router = useRouter();
  const me = useMe();
  useEffect(() => {
    if (me.isSuccess && !me.data) router.replace("/login");
    else if (me.data && !me.data.signedUp) router.replace("/signup"); // 가입 정보부터
  }, [me.isSuccess, me.data, router]);
  if (!me.data || !me.data.signedUp) return <Loading label="준비하는 중" />;

  return (
    <main className="mx-auto max-w-md lg:max-w-5xl px-5 lg:px-10 pt-safe pb-12">
      <header className="mt-2 mb-4 lg:mb-8">
        <p className="text-[14px] text-ink-soft">처음 오셨네요</p>
        <h1 className="font-[family-name:var(--font-display)] text-[28px] lg:text-[36px] leading-tight">{me.data.name}님의 마을을 만들어요</h1>
      </header>
      <ProfileEditor mode="onboarding" />
    </main>
  );
}
