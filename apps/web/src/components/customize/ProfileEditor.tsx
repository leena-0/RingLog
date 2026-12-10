"use client";

import { useQueryClient } from "@tanstack/react-query";
import clsx from "clsx";
import { useRouter } from "next/navigation";
import { startTour } from "@/lib/tour";
import { useState } from "react";
import { api } from "@/lib/api";
import type { Goal, Village } from "@/lib/api/types";
import { CHARACTERS, DEFAULT_PERSON, HATS_ART_READY, ISLAND_FILTER, LANDS, OUTFITS, PEOPLE, landOf, landSky, personAvailable, type LandTheme } from "@/lib/customize";
import { useMe } from "@/lib/hooks/queries";
import { ART, PaintedBadge } from "../village/ArtSprite";
import { Card } from "../ui/Card";
import { LandBackdrop } from "../village/LandBackdrop";
import { VillageScene } from "../village/VillageScene";

const STEPS = ["캐릭터", "나이테 땅", "마을 이름"] as const;

/** 미리보기용 예시 건물: 완공·공사 중·골조 단계를 하나씩 보여 준다 */
const exampleGoal = (id: number, stage: Goal["stage"], floors: number, craneActive: boolean): Goal => ({
  id, quarterId: 0, companyGoalId: 0, companyGoalTitle: "", title: "", doneCriteria: "", createdById: 0, isShared: false, members: [],
  workDays: floors * 5, floors, nextFloorIn: 3, lastWorkDate: null, craneActive, stage, completedAt: null,
});

const EXAMPLE_VILLAGE: Village = {
  quarter: { id: 0, label: "이번 분기", startDate: "", endDate: "", isCurrent: true },
  today: "",
  goals: [exampleGoal(-1, "completed", 3, false), exampleGoal(-2, "building", 2, true), exampleGoal(-3, "frame", 0, true)],
  rings: [],
  flowers: [],
  mailboxCount: 0,
};

/** 내 마을 화면과 같은 땅별 배경 그림 (그림을 받기 전에는 같은 땅의 하늘색) */
const SKY_ART = ["forest", "blossom", "snow", "autumn"];
function landBg(t: LandTheme) {
  const land = SKY_ART.includes(t.id) ? t.id : "forest";
  return `url(${ART}/bg-sky-${land}.webp) center / cover no-repeat, ${landSky(t)}`;
}

/** 나이테 땅 고르기 카드 속 작은 그림 */
function LandMini({ t }: { t: LandTheme }) {
  return (
    <div className="relative isolate overflow-hidden rounded-[16px]" style={{ background: landBg(t) }}>
      <LandBackdrop land={t} still count={9} />
      <svg viewBox="-110 40 1756 900" className="block h-auto w-full" aria-hidden="true">
        <image href="/art/ringlog-v1/island-rings.webp" width={1536} height={1024}
          style={{ filter: ISLAND_FILTER }} />
      </svg>
    </div>
  );
}

export function ProfileEditor({ mode }: { mode: "onboarding" | "edit" }) {
  const router = useRouter();
  const qc = useQueryClient();
  const me = useMe();
  const p = me.data?.profile;
  const [step, setStep] = useState(0);
  const [personId, setPersonId] = useState<string>(p?.personId && personAvailable(p.personId) ? p.personId : DEFAULT_PERSON);
  const [characterId, setCharacterId] = useState<string>(p?.characterId ?? "sprout");
  const [outfitId, setOutfitId] = useState<string>(p?.outfitId ?? "pink");
  const [landId, setLandId] = useState<string>(p?.landId ?? "forest");
  const [villageName, setVillageName] = useState<string>(p?.villageName ?? (me.data ? `${me.data.name}의 마을` : ""));
  const [saving, setSaving] = useState(false);

  const finish = async () => {
    setSaving(true);
    await api.saveProfile({ personId, characterId, outfitId, landId, villageName: villageName || `${me.data?.name ?? ""}의 마을` });
    await qc.invalidateQueries();
    // 처음 마을을 만든 사람은 링링이 안내부터
    if (mode === "onboarding" && me.data) startTour(me.data.id);
    router.replace("/");
  };

  const last = step === STEPS.length - 1;
  const theme = landOf(landId);

  return (
    <div className="lg:grid lg:grid-cols-[minmax(0,1.15fr)_minmax(0,1fr)] lg:gap-10 lg:items-start">
      {/* 넓은 화면: 미리보기 윗선을 오른쪽 단계 탭과 맞추고, 고르기 칸을 내려도 미리보기는 화면에 붙어 있다.
          (단계마다 오른쪽 길이가 달라서 세로 가운데로 맞추면 단계를 바꿀 때마다 미리보기가 위아래로 움직인다) */}
      <div className="lg:sticky lg:top-6">
        <div className="relative isolate rounded-[var(--radius-blob)] overflow-hidden shadow-[var(--shadow-soft)] border-2 border-paper" style={{ background: landBg(theme) }}>
          <LandBackdrop land={theme} />
          <VillageScene village={EXAMPLE_VILLAGE} preview onOpenGuestbook={() => undefined} theme={theme} me={{ personId, characterId, outfitId }} villageName={villageName || undefined} />
        </div>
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
                  i === step ? "border-[#8a6a4f] bg-[#8a6a4f] text-[#fffaf0]" : i < step ? "border-[var(--color-leaf-glass)] bg-[var(--color-leaf-soft)] text-[var(--color-leaf-ink)]" : "bg-paper border-line text-ink-soft",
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
            <p className="text-[14px] text-ink-soft">사람, 모자, 옷 색을 골라요. 고른 모자를 안전모 삼아 마을에서 건물을 지어요.</p>
            <h3 className="font-[family-name:var(--font-display)] text-[17px] mt-4">사람</h3>
            <div className="mt-2 grid grid-cols-4 gap-2">
              {PEOPLE.map((person) => {
                const ready = personAvailable(person.id);
                return (
                  <button
                    key={person.id}
                    type="button"
                    aria-pressed={personId === person.id}
                    aria-label={ready ? person.name : `${person.name} (그림 준비 중)`}
                    disabled={!ready}
                    onClick={() => setPersonId(person.id)}
                    className={clsx(
                      "flex flex-col items-center rounded-[18px] border-2 bg-paper py-2 transition-transform active:scale-95 disabled:cursor-not-allowed",
                      personId === person.id ? "border-[#8a6a4f] bg-[#f3e6cf]" : ready ? "border-line hover:border-[var(--color-leaf-glass)]" : "border-dashed border-line opacity-60",
                    )}
                  >
                    {ready
                      ? <PaintedBadge person={person.id} outfitId={outfitId} bare size={84} />
                      : <span className="grid size-[84px] place-items-center rounded-full bg-[#efe8da] text-[11px] text-ink-soft" aria-hidden="true">준비 중</span>}
                  </button>
                );
              })}
            </div>
            {HATS_ART_READY && <>
            <h3 className="font-[family-name:var(--font-display)] text-[17px] mt-5">모자</h3>
            <div className="mt-2 grid grid-cols-3 gap-2.5">
              {CHARACTERS.map((c) => (
                <button
                  key={c.id}
                  type="button"
                  aria-pressed={characterId === c.id}
                  aria-label={c.name}
                  onClick={() => setCharacterId(c.id)}
                  className={clsx(
                    "flex flex-col items-center rounded-[22px] border-2 bg-paper py-2 transition-transform active:scale-95",
                    characterId === c.id ? "border-[#8a6a4f] bg-[#f3e6cf]" : "border-line hover:border-[var(--color-leaf-glass)]",
                  )}
                >
                  <PaintedBadge person={personId} kind={c.id} outfitId={outfitId} size={76} />
                </button>
              ))}
            </div>
            </>}
            <h3 className="font-[family-name:var(--font-display)] text-[17px] mt-5">옷 색</h3>
            <div className="mt-2 flex flex-wrap gap-2.5">
              {OUTFITS.map((o) => (
                <button
                  key={o.id}
                  type="button"
                  aria-label={o.name}
                  aria-pressed={outfitId === o.id}
                  onClick={() => setOutfitId(o.id)}
                  className={clsx("size-11 rounded-full border-4", outfitId === o.id ? "border-[#8a6a4f]" : "border-paper shadow-[var(--shadow-soft)]")}
                  style={{ background: o.color }}
                />
              ))}
            </div>
          </section>
        )}

        {step === 1 && (
          <section className="mt-5">
            <h2 className="font-[family-name:var(--font-display)] text-[22px]">나이테 땅을 골라요</h2>
            <p className="text-[14px] text-ink-soft">실제 마을 그림을 보며 계절과 분위기를 골라요</p>
            <div className="mt-3 grid grid-cols-2 gap-2.5">
              {LANDS.map((l) => (
                <button
                  key={l.id}
                  type="button"
                  aria-pressed={landId === l.id}
                  onClick={() => setLandId(l.id)}
                  className={clsx("rounded-[22px] border-2 bg-paper p-2 text-left transition-transform active:scale-95", landId === l.id ? "border-[#8a6a4f] bg-[#f3e6cf]" : "border-line hover:border-[var(--color-leaf-glass)]")}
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
              <span className="text-[14px] text-ink-soft">그루터기 앞에 새겨져요</span>
              <input
                value={villageName}
                maxLength={16}
                onChange={(e) => setVillageName(e.target.value)}
                className="w-full rounded-2xl border-2 border-line bg-paper px-4 py-3 text-[16px] outline-none focus:border-[#8a6a4f]"
              />
            </label>
            <Card className="mt-4 bg-lemon-soft border-lemon text-[14px] leading-relaxed">
              이제 Slack 일지 채널에 평소처럼 쓰기만 하면 돼요. &lsquo;오늘 한 일&rsquo;이 목표에 연결될 때마다 이 땅에 건물이 올라가요.
            </Card>
          </section>
        )}

        {/* 단계 버튼은 스크롤해도 아래에 붙어 있어, 저장·다음을 찾으려고 내려가지 않아도 된다 */}
        <div className="profile-actions">
          {step > 0 && (
            <button type="button" className="candy candy-white flex-1" onClick={() => setStep((s) => s - 1)}>
              이전
            </button>
          )}
          {last || mode === "edit" ? (
            <button type="button" className="candy candy-mint flex-[2]" disabled={saving} onClick={finish}>
              {saving ? "땅 다지는 중…" : mode === "edit" ? "저장하기" : "내 마을로 가기"}
            </button>
          ) : null}
          {!last && (
            <button type="button" className={clsx("candy flex-[2]", mode === "edit" ? "candy-white" : "candy-mint")} onClick={() => setStep((s) => s + 1)}>
              다음
            </button>
          )}
        </div>
      </div>
    </div>
  );
}
