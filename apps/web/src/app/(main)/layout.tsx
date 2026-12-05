"use client";

import { useRouter } from "next/navigation";
import { useEffect, type ReactNode } from "react";
import { Sidebar } from "@/components/ui/Sidebar";
import { TabBar } from "@/components/ui/TabBar";
import { Loading } from "@/components/ui/States";
import { useMe, useVillage } from "@/lib/hooks/queries";

/** 로그인한 사람만 들어오는 영역. 아래에 탭바가 붙는다. */
export default function MainLayout({ children }: { children: ReactNode }) {
  const router = useRouter();
  const me = useMe();
  const village = useVillage(!!me.data);

  useEffect(() => {
    if (me.isSuccess && !me.data) router.replace("/login");
    else if (me.data && !me.data.profile) router.replace("/onboarding"); // 캐릭터·땅을 아직 안 골랐으면
  }, [me.isSuccess, me.data, router]);

  if (me.isPending || !me.data || !me.data.profile) return <Loading label="마을로 가는 중" />;

  return (
    <>
      <Sidebar me={me.data} badge={village.data?.mailboxCount} />
      <div className="min-h-dvh pb-28 lg:pb-12 lg:pl-64">
        <div className="mx-auto max-w-md lg:max-w-6xl lg:px-6 lg:pt-4">{children}</div>
      </div>
      <TabBar badge={village.data?.mailboxCount} />
    </>
  );
}
