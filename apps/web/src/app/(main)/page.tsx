"use client";

import { useRouter } from "next/navigation";
import { ErrorBox, Loading } from "@/components/ui/States";
import { VillageScene } from "@/components/village/VillageScene";
import { landOf } from "@/lib/customize";
import { useMe, useVillage } from "@/lib/hooks/queries";

export default function VillagePage() {
  const router = useRouter();
  const me = useMe();
  const { data: v, isPending, error } = useVillage();

  if (isPending) return <Loading label="마을을 그리는 중" />;
  if (error || !v) return <ErrorBox error={error} />;

  const profile = me.data?.profile;

  return (
    <main className="relative flex min-h-0 flex-1 flex-col px-2 pb-1 sm:px-6">
      <h1 className="sr-only">{profile?.villageName ?? "내 도시"}</h1>
      <div className="mx-auto min-h-0 w-full max-w-[1440px] flex-1">
        <VillageScene
          village={v}
          transparentSky
          fit
          theme={landOf(profile?.landId)}
          me={profile ? { userId: me.data?.id, characterId: profile.characterId, outfitId: profile.outfitId } : null}
          villageName={profile?.villageName}
          onSelectGoal={(id) => router.push(`/goals/${id}`)}
          onSelectRing={(qid) => router.push(`/album/${qid}`)}
          onOpenMailbox={() => router.push("/mailbox")}
        />
      </div>
    </main>
  );
}
