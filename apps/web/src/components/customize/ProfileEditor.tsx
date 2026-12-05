"use client";

import { useQueryClient } from "@tanstack/react-query";
import clsx from "clsx";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { api } from "@/lib/api";
import type { Village } from "@/lib/api/types";
import { CHARACTERS, LANDS, OUTFITS, landOf, type LandTheme } from "@/lib/customize";
import { useMe, useVillage } from "@/lib/hooks/queries";
import { CharacterBadge } from "../character/Character";
import { Card } from "../ui/Card";
import { Tree } from "../village/Tree";
import { VillageScene } from "../village/VillageScene";

const STEPS = ["캐릭터", "나이테 땅", "마을 이름"] as const;

const EMPTY_VILLAGE: Village = {
  quarter: { id: 0, label: "이번 분기", startDate: "", endDate: "", isCurrent: true },
  today: "",
  goals: [],
  rings: [],
  flowers: [],
  mailboxCount: 0,
};

/** 나이테 땅 고르기 카드 속 작은 그림 */
function LandMini({ t }: { t: LandTheme }) {
  return (
    <svg viewBox="0 0 120 80" className="w-full h-auto" aria-hidden="true">
      <rect width={120} height={80} rx={14} fill={t.sky[0]} />
      <ellipse cx={60} cy={56} rx={46} ry={18} fill={t.bark} />
      <rect x={14} y={46} width={92} height={10} fill={t.bark} />
      <ellipse cx={60} cy={46} rx={46} ry={18} fill={t.ring[0]} stroke={t.ringStroke} />
      <ellipse cx={60} cy={46} rx={38} ry={14.5} fill={t.ring[1]} stroke={t.ringStroke} />
      <ellipse cx={60} cy={46} rx={30} ry={11} fill={t.ground} stroke={t.groundStroke} />
      <Tree kind={t.trees[0]} x={26} y={40} s={0.7} />
      <Tree kind={t.trees[1]} x={94} y={42} s={0.62} />
      <rect x={52} y={32} width={14} height={14} rx={2} fill="#FFB8CC" stroke="#4A3651" strokeWidth={0.7} />
      <path d="M50 32 L59 25 L68 32Z" fill="#E0638B" stroke="#4A3651" strokeWidth={0.7} />
    </svg>
  );
}

export function ProfileEditor({ mode }: { mode: "onboarding" | "edit" }) {
  const router = useRouter();
  const qc = useQueryClient();
  const me = useMe();
  const village = useVillage(!!me.data);
  const p = me.data?.profile;
  const [step, setStep] = useState(0);
  const [characterId, setCharacterId] = useState<string>(p?.characterId ?? "sprout");
  const [outfitId, setOutfitId] = useState<string>(p?.outfitId ?? "pink");
  const [landId, setLandId] = useState<string>(p?.landId ?? "forest");
  const [villageName, setVillageName] = useState<string>(p?.villageName ?? (me.data ? `${me.data.name}의 마을` : ""));
  const [saving, setSaving] = useState(false);

  const finish = async () => {
    setSaving(true);
    await api.saveProfile({ characterId, outfitId, landId, villageName: villageName || `${me.data?.name ?? ""}의 마을` });
    await qc.invalidateQueries();
    router.replace("/");
  };

  const last = step === STEPS.length - 1;
  const theme = landOf(landId);

  return (
    <div className="lg:grid lg:grid-cols-[minmax(0,1.15fr)_minmax(0,1fr)] lg:gap-8 lg:items-start">
      <div className="lg:sticky lg:top-6">
        <div className="rounded-[var(--radius-blob)] overflow-hidden shadow-[var(--shadow-soft)] border-2 border-paper">
          <VillageScene village={village.data ?? EMPTY_VILLAGE} theme={theme} me={{ characterId, outfitId }} villageName={villageName || undefined} />
        </div>
        <p className="text-center text-[13px] text-ink-soft mt-2">미리보기 · 고르는 대로 바로 바뀌어요</p>
      </div>

      <div className="mt-5 lg:mt-0">
        <ol className="flex gap-2" aria-label="단계">
          {STEPS.map((s, i) => (
            <li key={s} className="flex-1">
              <button
                type="button"
                onClick={() => (mode === "edit" || i <= step) && setStep(i)}
                aria-current={i === step ? "step" : undefined}
                className={clsx(
                  "w-full min-h-11 rounded-full font-[family-name:var(--font-display)] text-[14px] border-2",
                  i === step ? "bg-pink border-pink-deep" : i < step ? "bg-mint-soft border-mint" : "bg-paper border-line text-ink-soft",
                )}
              >
                {i + 1}. {s}
              </button>
            </li>
          ))}
        </ol>

        {step === 0 && (
          <section className="mt-5">
            <h2 className="font-[family-name:var(--font-display)] text-[22px]">나를 닮은 캐릭터를 골라요</h2>
            <p className="text-[14px] text-ink-soft">공동 목표 건물에서는 이 캐릭터가 안전모를 쓰고 일해요</p>
            <div className="mt-3 grid grid-cols-3 gap-2.5">
              {CHARACTERS.map((c) => (
                <button
                  key={c.id}
                  type="button"
                  aria-pressed={characterId === c.id}
                  onClick={() => setCharacterId(c.id)}
                  className={clsx(
                    "flex flex-col items-center rounded-[22px] border-2 bg-paper pt-2 pb-2.5 transition-transform active:scale-95",
                    characterId === c.id ? "border-pink-deep bg-pink-soft" : "border-line",
                  )}
                >
                  <CharacterBadge kind={c.id} outfitId={outfitId} size={72} />
                  <span className="font-[family-name:var(--font-display)] text-[15px]">{c.name}</span>
                </button>
              ))}
            </div>
            <h3 className="font-[family-name:var(--font-display)] text-[17px] mt-5">옷 색</h3>
            <div className="mt-2 flex flex-wrap gap-2.5">
              {OUTFITS.map((o) => (
                <button
                  key={o.id}
                  type="button"
                  aria-label={o.name}
                  aria-pressed={outfitId === o.id}
                  onClick={() => setOutfitId(o.id)}
                  className={clsx("size-11 rounded-full border-4", outfitId === o.id ? "border-ink" : "border-paper shadow-[var(--shadow-soft)]")}
                  style={{ background: o.color }}
                />
              ))}
            </div>
          </section>
        )}

        {step === 1 && (
          <section className="mt-5">
            <h2 className="font-[family-name:var(--font-display)] text-[22px]">나이테 땅을 골라요</h2>
            <p className="text-[14px] text-ink-soft">분기가 지날 때마다 이 땅에 나이테가 한 겹씩 늘어요</p>
            <div className="mt-3 grid grid-cols-2 gap-2.5">
              {LANDS.map((l) => (
                <button
                  key={l.id}
                  type="button"
                  aria-pressed={landId === l.id}
                  onClick={() => setLandId(l.id)}
                  className={clsx("rounded-[22px] border-2 bg-paper p-2 text-left transition-transform active:scale-95", landId === l.id ? "border-pink-deep bg-pink-soft" : "border-line")}
                >
                  <LandMini t={l} />
                  <span className="block font-[family-name:var(--font-display)] text-[15px] mt-1.5 px-1">{l.name}</span>
                  <span className="block text-[12px] text-ink-soft px-1">{l.desc}</span>
                </button>
              ))}
            </div>
          </section>
        )}

        {step === 2 && (
          <section className="mt-5">
            <h2 className="font-[family-name:var(--font-display)] text-[22px]">마을 이름을 지어요</h2>
            <label className="mt-3 flex flex-col gap-1.5">
              <span className="text-[14px] text-ink-soft">그루터기 앞에 새겨져요 (나만 볼 수 있어요)</span>
              <input
                value={villageName}
                maxLength={16}
                onChange={(e) => setVillageName(e.target.value)}
                className="w-full rounded-2xl border-2 border-line bg-paper px-4 py-3 text-[16px] outline-none focus:border-pink"
              />
            </label>
            <Card className="mt-4 bg-lemon-soft border-lemon text-[14px] leading-relaxed">
              이제 Slack 일지 채널에 평소처럼 쓰기만 하면 돼요. &lsquo;오늘 한 일&rsquo;이 목표에 연결될 때마다 이 땅에 건물이 올라가요.
            </Card>
          </section>
        )}

        <div className="mt-6 flex gap-2">
          {step > 0 && (
            <button type="button" className="candy candy-white flex-1" onClick={() => setStep((s) => s - 1)}>
              이전
            </button>
          )}
          {last || mode === "edit" ? (
            <button type="button" className="candy flex-[2]" disabled={saving} onClick={finish}>
              {saving ? "땅 다지는 중…" : mode === "edit" ? "저장하기" : "내 마을로 가기"}
            </button>
          ) : null}
          {!last && (
            <button type="button" className={clsx("candy flex-[2]", mode === "edit" && "candy-white")} onClick={() => setStep((s) => s + 1)}>
              다음
            </button>
          )}
        </div>
      </div>
    </div>
  );
}
