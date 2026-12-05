"use client";

import { ProfileEditor } from "@/components/customize/ProfileEditor";
import { TopBar } from "@/components/ui/TopBar";

export default function CustomizePage() {
  return (
    <main>
      <TopBar title="마을 꾸미기" back="/" sub="캐릭터, 나이테 땅, 마을 이름을 언제든 바꿀 수 있어요" />
      <div className="px-5 lg:px-0 pb-6">
        <ProfileEditor mode="edit" />
      </div>
    </main>
  );
}
