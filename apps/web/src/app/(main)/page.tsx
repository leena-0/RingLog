"use client";

import { useEffect, useState } from "react";
import { GuestbookDialog } from "@/components/guestbook/GuestbookDialog";
import { useRouter } from "next/navigation";
import { ErrorBox, Loading } from "@/components/ui/States";
import { VillageScene } from "@/components/village/VillageScene";
import { landOf } from "@/lib/customize";
import { useGuestbookNotifications, useMe, useVillage } from "@/lib/hooks/queries";

export default function VillagePage() {
  const router = useRouter();
  const [guestbookOpen, setGuestbookOpen] = useState(false);
  const me = useMe();
  const guestbook = useGuestbookNotifications(Boolean(me.data));
  const { data: v, isPending, error } = useVillage();

  useEffect(() => {
    const open = () => setGuestbookOpen(true);
    window.addEventListener("open-guestbook", open);
    if (new URLSearchParams(window.location.search).get("guestbook") === "1") {
      open();
    }
    return () => window.removeEventListener("open-guestbook", open);
  }, []);

  if (isPending) return <Loading label="마을을 그리는 중" />;
  if (error || !v) return <ErrorBox error={error} />;

  const profile = me.data?.profile;

  return (
    <main className="relative flex min-h-0 flex-1 flex-col px-2 pb-1 sm:px-6">
      <div className="mx-auto mt-3 min-h-0 w-full max-w-[1440px] flex-1">
        <VillageScene
          village={v}
          transparentSky
          fit
          theme={landOf(profile?.landId)}
          me={profile ? { userId: me.data?.id, personId: profile.personId, characterId: profile.characterId, outfitId: profile.outfitId } : null}
          villageName={profile?.villageName || `${me.data?.name ?? "나"}의 마을`}
          onSelectGoal={(id) => router.push(`/goals/${id}`)}
          onSelectRing={(qid) => router.push(`/album/${qid}`)}
          onEditAvatar={() => router.push("/customize")}
          onOpenGuestbook={() => setGuestbookOpen(true)}
          guestbookUnreadCount={guestbook.data?.unreadCount ?? 0}
          onOpenMailbox={() => router.push("/mailbox")}
        />
      </div>
      {me.data && <GuestbookDialog userId={me.data.id} villageName={profile?.villageName ?? "내 마을"} open={guestbookOpen} onClose={() => setGuestbookOpen(false)} isOwner />}
    </main>
  );
}
