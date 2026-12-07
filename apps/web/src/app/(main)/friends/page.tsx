"use client";
import Link from "next/link";
import { useColleagues } from "@/lib/hooks/queries";
import { TopBar } from "@/components/ui/TopBar";
import { ErrorBox, Loading, Empty } from "@/components/ui/States";
import { Avatar } from "@/components/ui/Avatar";
export default function FriendsPage() {
 const users = useColleagues();
 if (users.isPending) return <Loading />;
 if (users.error) return <ErrorBox error={users.error} />;
 return <main><TopBar title="이웃 마을" sub="동료의 마을에 놀러 가고 방명록에 인사를 남겨요. 함께 세운 건물만 볼 수 있어요." />
 <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">{users.data?.map(u => <Link className="flex items-center gap-4 rounded-3xl bg-white/80 p-6 hover:bg-white" href={`/friends/${u.id}`} key={u.id}><Avatar name={u.name} id={u.id} size={48}/><div><h2 className="font-semibold">{u.profile?.villageName || `${u.name}의 마을`}</h2><p className="text-sm text-ink-soft">{u.name} · 놀러 가기 →</p></div></Link>)}</div>
 {!users.data?.length && <Empty>아직 방문할 이웃이 없어요</Empty>}</main>;
}
