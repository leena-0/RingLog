"use client";

import { usePathname, useRouter } from "next/navigation";
import { useEffect, type ReactNode } from "react";
import { SiteFooter } from "@/components/ui/SiteFooter";
import { SiteHeader } from "@/components/ui/SiteHeader";
import { ErrorBox, Loading } from "@/components/ui/States";
import { landOf } from "@/lib/customize";
import { useMe } from "@/lib/hooks/queries";

/** 로그인한 사람만 들어오는 영역. */
export default function MainLayout({ children }: { children: ReactNode }) {
  const router = useRouter();
  const path = usePathname();
  const me = useMe();

  useEffect(() => {
    if (me.isSuccess && !me.data) router.replace("/login");
    else if (me.data && !me.data.signedUp) router.replace("/signup"); // 부서·동의를 아직 안 했으면
    else if (me.data && !me.data.profile) router.replace("/onboarding"); // 캐릭터·땅을 아직 안 골랐으면
  }, [me.isSuccess, me.data, router]);

  if (me.isPending) return <Loading label="마을로 가는 중" />;
  if (me.isError) return <ErrorBox error={me.error} />;
  if (!me.data || !me.data.signedUp || !me.data.profile) return <Loading label="마을로 가는 중" />;

  return (
    <div className={path === "/" ? "flex h-dvh flex-col overflow-hidden" : "flex min-h-dvh flex-col"} style={{ background: `linear-gradient(to bottom, ${landOf(me.data.profile.landId).sky[0]}, ${landOf(me.data.profile.landId).sky[1]})` }}>
      <SiteHeader me={me.data} />
      <div className={path === "/" ? "flex min-h-0 flex-1 flex-col" : "mx-auto flex w-full max-w-6xl flex-1 flex-col px-4 py-5 sm:px-6"}>{children}</div>
      <SiteFooter />
    </div>
  );
}
