"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { LandBackdrop } from "@/components/village/LandBackdrop";
import { landOf, landSky } from "@/lib/customize";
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
      {/* 내 마을과 같은 모습: 화면 전체에 주인의 하늘과 떨어지는 잎 */}
      <div className="absolute inset-0 -z-10" style={{ background: landSky(land) }} aria-hidden="true" />
      <LandBackdrop land={land} />
      <div className="relative mx-auto mt-3 min-h-0 w-full max-w-[1440px] flex-1">
        <Link href="/" className="candy candy-white absolute left-2 top-2 z-10"
          style={{ minHeight: 36, padding: "0 14px", fontSize: 14 }}>
          ← 나의 마을로 돌아가기
        </Link>
        {/* 꾸미기 전(프로필 없음)이어도 기본 캐릭터가 마을에 서 있다 */}
        <VillageScene village={village} visiting transparentSky fit theme={land} villageName={name}
          me={{ userId: owner.id, personId: owner.profile?.personId ?? null, characterId: owner.profile?.characterId ?? null, outfitId: owner.profile?.outfitId ?? null }}
          onOpenGuestbook={() => setGuestbookOpen(true)} />
      </div>
      {/* 섬 뿌리 덩굴이 아래로 늘어져서, 가리지 않게 섬 위에 띄운다 */}
      <p className="relative z-10 mx-auto mb-2 rounded-full bg-[#fffaf0]/90 px-4 py-1.5 text-center text-sm font-semibold text-[#5f5a4b] shadow-sm">
        {owner.name}님의 방명록 게시판을 눌러 인사를 남겨요
      </p>
      <GuestbookDialog key={id} userId={id} villageName={name} open={guestbookOpen} onClose={() => setGuestbookOpen(false)} />
    </main>
  );
}
