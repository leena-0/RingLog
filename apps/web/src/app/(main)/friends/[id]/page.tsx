"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { SkyBackdrop } from "@/components/village/SkyBackdrop";
import { landOf } from "@/lib/customize";
import { VillageScene } from "@/components/village/VillageScene";
import { GuestbookDialog } from "@/components/guestbook/GuestbookDialog";
import { ErrorBox, Loading } from "@/components/ui/States";

export default function VisitPage() {
  const id = Number(useParams<{ id: string }>()?.id);
  const [guestbookOpen, setGuestbookOpen] = useState(false);
  const visit = useQuery({ queryKey: ["visit", id], queryFn: () => api.visit(id) });
  if (visit.isPending) return <Loading />;
  if (visit.error || !visit.data) return <ErrorBox error={visit.error} />;
  const { owner, village } = visit.data;
  const name = owner.profile?.villageName || `${owner.name}의 마을`;

  const land = landOf(owner.profile?.landId);

  return (
    // main에 position을 주지 않아야 아래 하늘이 레이아웃 셸(헤더 포함) 전체에 깔린다
    <main className="flex min-h-0 flex-1 flex-col px-2 pb-1 sm:px-6">
      {/* 내 마을과 같은 배경: 주인이 고른 땅의 풍경 그림, 양옆 구름, 떨어지는 잎 (layout의 내 마을과 같은 SkyBackdrop) */}
      <SkyBackdrop theme={land} />
      <div className="relative mx-auto mt-3 min-h-0 w-full max-w-[1440px] flex-1">
        <Link href="/" className="candy candy-white candy-solid absolute left-2 top-2 z-10">
          {/* 작은 집 아이콘: 내 마을로 돌아간다 */}
          <svg aria-hidden="true" viewBox="0 0 24 24" className="size-4" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round"><path d="M4 11.5 12 5l8 6.5" /><path d="M6.5 10v8.5h11V10" /><path d="M10.5 18.5v-4.5h3v4.5" /></svg>
          나의 마을로 돌아가기
        </Link>
        {/* 꾸미기 전(프로필 없음)이어도 기본 캐릭터가 마을에 서 있다 */}
        <VillageScene village={village} visiting transparentSky fit theme={land} villageName={name}
          me={{ userId: owner.id, personId: owner.profile?.personId ?? null, characterId: owner.profile?.characterId ?? null, outfitId: owner.profile?.outfitId ?? null }}
          onOpenGuestbook={() => setGuestbookOpen(true)}
          greeting={"놀러 와줘서 고마워요!\n방명록에 한마디 남겨 줄래요?"} />
      </div>
      <GuestbookDialog key={id} userId={id} villageName={name} open={guestbookOpen} onClose={() => setGuestbookOpen(false)} />
    </main>
  );
}
