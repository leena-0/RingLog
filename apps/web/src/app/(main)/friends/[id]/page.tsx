"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { landOf } from "@/lib/customize";
import { VillageScene } from "@/components/village/VillageScene";
import { VillageNameplate } from "@/components/village/VillageNameplate";
import { GuestbookDialog } from "@/components/guestbook/GuestbookDialog";
import { ErrorBox, Loading } from "@/components/ui/States";

export default function VisitPage() {
  const id = Number(useParams<{ id: string }>().id);
  const [guestbookOpen, setGuestbookOpen] = useState(false);
  const visit = useQuery({ queryKey: ["visit", id], queryFn: () => api.visit(id) });
  if (visit.isPending) return <Loading />;
  if (visit.error || !visit.data) return <ErrorBox error={visit.error} />;
  const { owner, village } = visit.data;
  const name = owner.profile?.villageName || `${owner.name}의 마을`;

  return (
    <main className="-mb-2">
      <div className="relative mx-auto mt-4 max-w-3xl">
        <Link href="/" className="candy candy-white absolute left-2 top-2 z-10"
          style={{ minHeight: 36, padding: "0 14px", fontSize: 14 }}>
          ← 나의 마을로 돌아가기
        </Link>
        <VillageScene village={village} visiting theme={landOf(owner.profile?.landId)}
          villageName={name} me={owner.profile} onOpenGuestbook={() => setGuestbookOpen(true)} />
      </div>
      <div className="-mt-3 pb-2">
        <VillageNameplate name={name} owner={owner.profile?.villageName ? `${owner.name}님` : undefined}>
          함께 세운 건물의 외형만 볼 수 있어요 · 방명록 게시판을 눌러 인사를 남겨요
        </VillageNameplate>
      </div>
      <GuestbookDialog key={id} userId={id} villageName={name} open={guestbookOpen} onClose={() => setGuestbookOpen(false)} />
    </main>
  );
}
