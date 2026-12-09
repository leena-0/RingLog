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

  return (
    <main className="-mb-2">
      <div className="relative isolate mx-auto mt-4 max-w-3xl overflow-hidden rounded-[var(--radius-blob)]" style={{ background: landSky(landOf(owner.profile?.landId)) }}>
        <LandBackdrop land={landOf(owner.profile?.landId)} />
        <Link href="/" className="candy candy-white absolute left-2 top-2 z-10"
          style={{ minHeight: 36, padding: "0 14px", fontSize: 14 }}>
          ← 나의 마을로 돌아가기
        </Link>
        <VillageScene village={village} visiting theme={landOf(owner.profile?.landId)}
          villageName={name} me={owner.profile} onOpenGuestbook={() => setGuestbookOpen(true)} />
      </div>
      <p className="pb-2 text-center text-xs text-ink-soft">
        {owner.name}님의 마을 · 방명록 게시판을 눌러 인사를 남겨요
      </p>
      <GuestbookDialog key={id} userId={id} villageName={name} open={guestbookOpen} onClose={() => setGuestbookOpen(false)} />
    </main>
  );
}
