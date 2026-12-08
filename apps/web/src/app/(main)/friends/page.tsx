"use client";

import Link from "next/link";
import { PaintedBadge } from "@/components/village/ArtSprite";
import { Empty, ErrorBox, Loading } from "@/components/ui/States";
import { TopBar } from "@/components/ui/TopBar";
import { outfitColor } from "@/lib/customize";
import { useColleagues } from "@/lib/hooks/queries";

export default function FriendsPage() {
  const users = useColleagues();
  if (users.isPending) return <Loading />;
  if (users.error) return <ErrorBox error={users.error} />;
  return (
    <main>
      <TopBar title="이웃 마을" icon="friends" kicker="NEIGHBORS" sub="동료의 마을에 놀러 가고 방명록에 인사를 남겨요." />
      <div className="grid gap-4 px-5 sm:grid-cols-2 lg:grid-cols-3 lg:px-0">
        {users.data?.map((u) => (
          <Link key={u.id} href={`/friends/${u.id}`} className="ring-card group flex items-center gap-4 p-5 transition-transform hover:-translate-y-0.5">
            <span className="grid size-14 shrink-0 place-items-center rounded-2xl" style={{ background: `color-mix(in srgb, ${outfitColor(u.profile?.outfitId)} 30%, #fffdf8)` }}>
              <PaintedBadge person={u.profile?.personId} kind={u.profile?.characterId} outfitId={u.profile?.outfitId} size={52} />
            </span>
            <span className="min-w-0 flex-1">
              <span className="block truncate font-semibold">{u.profile?.villageName || `${u.name}의 마을`}</span>
              <span className="mt-0.5 block text-sm text-ink-soft">{u.name}</span>
            </span>
            <span className="text-sm font-semibold text-[#8a6a4f] transition-transform group-hover:translate-x-1" aria-hidden="true">놀러 가기 →</span>
          </Link>
        ))}
      </div>
      {!users.data?.length && <Empty>아직 방문할 이웃이 없어요</Empty>}
    </main>
  );
}
