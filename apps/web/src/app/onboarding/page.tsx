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
      <h1 className="sr-only">{me.data.name}님의 마을 만들기</h1>
      <div className="pt-6 lg:pt-12"><ProfileEditor mode="onboarding" /></div>
    </main>
  );
}
