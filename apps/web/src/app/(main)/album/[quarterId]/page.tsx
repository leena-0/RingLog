"use client";

import { useParams } from "next/navigation";
import { GoalCard } from "@/components/goal/GoalCard";
import { Card } from "@/components/ui/Card";
import { Pill } from "@/components/ui/Pill";
import { Empty, ErrorBox, Loading } from "@/components/ui/States";
import { TopBar } from "@/components/ui/TopBar";
import { shortDate } from "@/lib/format";
import { useAlbum } from "@/lib/hooks/queries";

export default function AlbumPage() {
  const qid = Number(useParams<{ quarterId: string }>()?.quarterId);
  const { data, isPending, error } = useAlbum(qid);
  if (isPending) return <Loading label="앨범 펼치는 중" />;
  if (error || !data) return <ErrorBox error={error} />;
  const total = data.goals.reduce((s, g) => s + g.workDays, 0);
  return (
    <main>
      <TopBar title={`${data.quarter.label} 앨범`} back="/" sub="나이테 한 겹에 담긴 지난 분기" />
      <div className="px-5 lg:px-0 flex flex-col gap-3 lg:max-w-3xl">
        <Card className="grid grid-cols-3 text-center bg-[linear-gradient(180deg,#FFF6D6,#fff)]">
          <div><div className="text-[12px] text-ink-soft">건물</div><div className="font-[family-name:var(--font-display)] text-[22px]">{data.goals.length}채</div></div>
          <div><div className="text-[12px] text-ink-soft">완공</div><div className="font-[family-name:var(--font-display)] text-[22px]">{data.goals.filter((g) => g.stage === "completed").length}채</div></div>
          <div><div className="text-[12px] text-ink-soft">작업일</div><div className="font-[family-name:var(--font-display)] text-[22px]">{total}일</div></div>
        </Card>
        {data.goals.length === 0 && <Empty>이 분기에는 내 건물이 없었어요</Empty>}
        {data.goals.map((g, i) => <GoalCard key={g.id} goal={g} index={i} />)}
        {data.flowers.length > 0 && (
          <Card>
            <h2 className="font-[family-name:var(--font-display)] text-[17px]">그때 핀 꽃</h2>
            <div className="mt-2 flex flex-wrap gap-2">
              {data.flowers.map((f) => <Pill key={f.id} tone="pink">✿ {f.topic} · {shortDate(f.date)}</Pill>)}
            </div>
          </Card>
        )}
      </div>
    </main>
  );
}
